"""Synthetic lifecycle, camera and frame-selection checks without disc data."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "scripts"))
from body_benchmark import check_closeup, check_run, compare_gameplay, sweep

CPP = r"""
#include <cassert>
#include <cstring>
#include <cstdio>
#include "Bodies.hpp"
#include "BodyHooks.hpp"
using namespace bodies;

struct Probe {
    static int live;
    Probe() { ++live; }
    ~Probe() { --live; }
};
int Probe::live;
using Bank = Cache<Probe>;

static Camera straight = {{1,0,0,0,0,1,0,0,0,0,1,0},{0,1,0,1,0,1,0}};
static Point root{0,0,-3};

static int add(Bank& b, Key actor, Key floor, Point p, bool confirm=true) {
    b.spawn(actor,2);
    Actor& a = *b.find(actor);
    b.ground(a,floor);
    if (!b.reserve(a,straight,p,1,std::make_unique<Probe>())) return -1;
    int slot = a.reservation;
    if (confirm) {
        a.marked = true;
        assert(b.unlink(actor));
    }
    return slot;
}

static void lifetime() {
    Bank b;
    b.spawn(42,1);
    assert(!b.find(42));
    assert(add(b,42,0,root) == -1);
    int i = add(b,42,1,root,false);
    assert(i>=0 && !b.select(straight).count);
    assert(!b.settled(*b.find(42),{1,0,0}));
    assert(!b.unlink(42) && !Probe::live);  // no destruction request
    add(b,42,1,root,false);
    b.ground(*b.find(42),2);
    assert(!Probe::live);
    add(b,42,2,root,false);
    b.spawn(42,2);
    assert(!Probe::live); // unconfirmed reuse
    int a = add(b,42,2,root);
    int c = add(b,42,3,root);
    assert(a != c && b.entries[a].serial != b.entries[c].serial);
    assert(!b.unlink(42)); // duplicate unlink
    b.forget(42); // delayed factory release cannot delete an admitted copy
    assert(b.select(straight).count == 2);
    b.unload(2);
    assert(b.select(straight).count == 1 && !b.poses[a]);
    add(b,42,2,root);
    b.unload(2);
    assert(b.select(straight).count == 1);
    b.reset();
    assert(!Probe::live && !b.select(straight).count);
}

static void capacityTest() {
    Bank b;
    for (int i=0; i<capacity; ++i)
        assert(add(b,11,1,{0,0,float(i-capacity-1)}) == i);
    assert(add(b,11,1,root) == -1 && Probe::live == capacity);
    auto visible = b.select(straight);
    assert(visible.count == drawLimit);
    for (int i=0; i<drawLimit; ++i) assert(visible.indices[i]==capacity-drawLimit+i);
    b.entries[1].position = {0,0,30};
    b.entries[2].position = {0,0,90};
    b.entries[3].position = {0,0,90};
    assert(add(b,11,1,root) == 2); // farthest off camera, oldest on tie
    b.spawn(1,2);
    auto& actor = *b.find(1);
    b.ground(actor,1);
    assert(!b.reserve(actor,straight,root,1,nullptr));
    assert(Probe::live == capacity); // failed allocation does not evict
    for (int i=0; i<36000; ++i) assert(b.select(straight).count == drawLimit);
}

static void cameraTest() {
    Camera turn = {{0,1,0,7,-1,0,0,2,0,0,1,-4},{0,1,0,1,0,1,0}};
    Point p = {4,9,-20};
    assert((turn.world(transform(turn.view,p))-p).squared() < 1.e-8f);
    assert((turn.undoRotation(rotate<4>(turn.view,p))-p).squared() < 1.e-8f);
    assert(straight.visible({3.1f,0,-3},0.25f));
    assert(!straight.visible({5,0,-3},0.25f));
    assert(!straight.visible({0,0,3},0.25f));
    Bank b;
    add(b,1,2,root);
    assert(!b.select({}).count && b.select(straight).count==1);
}

// Exercise the production observation and packet interface without Metal.
namespace frozen {
struct Pose { bool failed=false; unsigned expected=3; Point root{}; int update=0; };
struct Tag { Key packet; Pose* pose; unsigned part; } tags[768], linked;
struct Pending {
    Key address, floor;
    uint64_t serial;
    std::unique_ptr<Pose> current;
} pending[8];
int tagCount, crowd;
Camera camera;
bool configured, tracing, enabled, scene, hold, gotFog;
unsigned partKind, frames, recorded, rejected, kept, draws, peak;
Pose* recording;
Cache<Pose> cache;
auto g_state = straight;
bool metal;
bool NativeModernRender() { return metal; }
namespace gx { bool EfbNativeVerify() { return false; } }
void invalidate(Key, bool) {}
void clearTags() { tagCount=0; linked={}; }
void finishCaptures() {}
int draw() { return 0; }
}
#include "BodyEvents.hpp"

static void interfaceTest() {
    namespace f = frozen;
    int actor = 0, floor = 0;
    auto id = Key(&actor);
    f::EnhancedSetBodies(true);
    f::metal = false;
    FEBodiesLevel(true);
    FEBodySpawn(&actor,2);
    assert(!FEBodyTracking(&actor));
    f::metal = true;
    FEBodiesLevel(false);
    assert(!f::enabled);
    f::EnhancedSetBodies(false);
    FEBodiesLevel(true);
    assert(!f::enabled);
    f::EnhancedSetBodies(true);
    FEBodiesLevel(true);
    FEBodySpawn(&actor,2);
    FEBodyFloor(&actor,&floor);
    FEBodyView(straight.view);
    float pos[] = {0,0,-3};
    assert(!FEBodyValid(&actor,pos,1,15,0,true,false,false,true));
    assert(!FEBodyValid(&actor,pos,2,0,0,true,false,false,true));
    assert(!FEBodyValid(&actor,pos,2,15,15,true,false,false,true));
    assert(!FEBodyValid(&actor,pos,2,15,0,true,true,false,true));
    assert(!FEBodyValid(&actor,pos,2,15,0,true,false,true,true));
    assert(!FEBodyValid(&actor,pos,2,15,0,false,false,false,true));
    assert(!FEBodyValid(&actor,pos,2,15,0,true,false,false,false));
    assert(FEBodyValid(&actor,pos,2,15,0,true,false,false,true));
    assert(!FEBodyBegin(&actor,pos,1,-0.01f,6));
    assert(!FEBodyBegin(&actor,pos,1,0,0));
    assert(!FEBodyBegin(&actor,pos,1,NAN,6));
    assert(!FEBodyBegin(&actor,pos,1,1,INFINITY));
    assert(!FEBodyBegin(&actor,pos,1,3.01f,6)); // already transparent
    // Into the Breach: the enemy leaves view before the old 15% delay.
    assert(FEBodyBegin(&actor,pos,2,0.1f,6));
    assert(f::recording && !FEBodyOpaque()); // sampling alone cannot hold the fade
    int packets[3];
    FEBodyTag(packets);
    FEBodyPart(2);
    FEBodyTag(packets+1);
    FEBodyPart(0);
    FEBodyTag(packets+2);
    FEBodyEnd();
    FEBodyLink(packets+1);
    assert(f::linked.pose && f::linked.part==2);
    auto* missed = f::linked.pose;
    FEBodyLink(packets+2);
    assert(!f::linked.pose && missed->failed); // fallback
    FEBodyLink(packets);
    assert(f::linked.part==1);
    f::linked = {};
    auto& a = *f::cache.find(id);
    assert(f::cache.reserve(a,straight,root,1,std::make_unique<f::Pose>()));
    assert(FEBodyBegin(&actor,pos,3,5,6));
    assert(FEBodyOpaque());
    FEBodyPart(2);
    assert(FEBodyOpaque());
    FEBodyPart(0);
    assert(!FEBodyOpaque());
    FEBodyEnd();
    assert(!FEBodyOpaque());
    assert(!FEBodyValid(&actor,pos,2,0,15,true,false,false,true));
    assert(a.reservation==-1);
    FEBodyMark(&actor);
    FEBodyUnlink(&actor);
    assert(!f::cache.select(straight).count);
    FEBodiesReset();
}

int main() {
    lifetime();
    capacityTest();
    cameraTest();
    interfaceTest();
    assert(!Probe::live);
}
"""


class BodyTests(unittest.TestCase):
    def test_cache_camera_and_game_interface(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "bodies"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    PROJECT / "apple",
                    "-x",
                    "c++",
                    "-",
                    "-o",
                    exe,
                ],
                input=CPP,
                text=True,
                check=True,
            )
            subprocess.run([exe], check=True)

    def test_gameplay_comparison_requires_matching_state_and_order(self):
        trace = "[state] tick 1 100\n[state] hit 2 1\n[state] tick 2 90\n"
        self.assertEqual(compare_gameplay(trace, trace, 2)["identical_events"], 1)
        for bad in [
            "",
            trace.replace("90", "91"),
            trace.replace("[state] hit 2 1", ""),
        ]:
            with self.assertRaises(ValueError):
                compare_gameplay(trace, bad, 2)

    def test_stress_requires_real_draws(self):
        trace = """[body] active=1 crowd=16
[check] classic=1 scale=3 aa=1 frame=2160x1344 visible=100 playing=1
[state] hit 1 1
[state] destroy 50 2 15 0 25
[body] reserved serial=1 frame=42 mask=7 parts=4 bytes=170000
[body] frames=200 reserved=1 retained=1 draws=1600 count=16 peak=16
"""
        check_run(trace, "16", 3)
        for bad in ["retained=1", "draws=1600", "peak=16", "mask=7", "active=1"]:
            with self.assertRaises(ValueError):
                check_run(trace.replace(bad, bad.split("=")[0] + "=0"), "16", 3)

    def test_sweep_clock_and_coverage(self):
        lines = []
        counts = [0, 1, 8, 16, 16, 8, 1, 0]
        last = 0
        for frame in range(64 * 60):
            second = 88 + frame / 60
            tick = frame * 1000 // 1001 + 1
            n = counts[frame // 480]
            if tick != last:
                lines.append(f"[step] {round(second * 1e6)} {tick} 1")
                lines.append(f"[body-ns] {1000 + n * 10000}")
                last = tick
            lines.append(f"[show] {round(second * 1e6)} {tick} 0")
            if frame % 60 == 0:
                lines.append(
                    f"[body] frames={frame} reserved=5 retained=5 draws=10000 count={n} peak=16"
                )
        trace = "\n".join(lines)
        data = sweep(trace)
        self.assertEqual([item["bodies"] for item in data["windows"]], counts)
        self.assertEqual(data["sixteen_bodies"]["seconds"], [112, 128])
        self.assertEqual(data["windows"][0]["submit_median_ms"], 0.001)
        self.assertEqual(data["windows"][3]["submit_p99_ms"], 0.161)
        with self.assertRaisesRegex(ValueError, "submission timings"):
            sweep(trace.replace("[body-ns]", "[missing]"))
        self.assertAlmostEqual(data["full_run"]["distinct_fps"], 59.94, delta=0.03)
        self.assertEqual(data["full_run"]["ticks"], data["full_run"]["retraces"])
        with self.assertRaisesRegex(ValueError, "coverage"):
            sweep(trace.replace("count=16 ", "count=8 "))

    def test_closeup_rejects_missing_body_or_changes_to_hud(self):
        trace = "[state] tick 3650 xyz\n[headless] 91 s: retrace 5755"
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp) / "off", Path(temp) / "on"
            a.mkdir()
            b.mkdir()
            header = b"P6\n720 448\n255\n"
            pixels = bytearray(720 * 448 * 3)
            (a / "frame091.ppm").write_bytes(header + pixels)
            (b / "frame091.ppm").write_bytes(header + pixels)
            with self.assertRaisesRegex(ValueError, "Missing body"):
                check_closeup(trace, trace, a, b, 1)
            pixels[-1] = 1
            (b / "frame091.ppm").write_bytes(header + pixels)
            with self.assertRaisesRegex(ValueError, "outside"):
                check_closeup(trace, trace, a, b, 1)
