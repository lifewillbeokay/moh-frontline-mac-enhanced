"""Repeatable input checks without a disc, display, mouse or controller."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import input_check
import menu_check
import mission_check

CHECK = r"""
#include "Controls.hpp"
#include "PointerInbox.hpp"
#include "Stick.hpp"
#include <cstring>
#include <cassert>
#include <limits>
using namespace pointer;

static void checkStick() {
    stick::Tuning pad;
    for (int x = -128; x <= 127; ++x) {
        for (int y = -128; y <= 127; ++y) {
            for (int mode = 0; mode < 3; ++mode) {
                const float orig[] = {y * .00035f, -x * .00035f};
                float output[] = {orig[0], orig[1]};
                pad.apply(mode != 0, mode == 2, x, y, output[0], output[1]);
                assert(!std::memcmp(orig, output, sizeof(orig)));
            }
        }
    }
    pad.set(stick::Look, 200);
    pad.set(stick::Aim, 50);
    pad.set(stick::Scope, 25);
    pad.set(stick::Invert, 1);
    auto check = [&](bool zoom, bool scope, int x, int y, float scale) {
        float pitch = 3, yaw = -4;
        pad.apply(zoom, scope, x, y, pitch, yaw);
        assert(std::abs(pitch + 3 * scale) < .00001f);
        assert(std::abs(yaw + 4 * scale) < .00001f);
    };
    check(false, false, 5, 5, 2);
    check(true, false, 5, 5, .5f);
    check(true, true, 5, 5, .25f);
    pad.set(stick::DeadZone, 20);
    check(false, false, 0, 0, 0);
    check(false, false, 15, 20, 0);
    const float r = 50.0f / 127;
    check(false, false, 30, 40, 2 * (r - .2f) / (.8f * r));
    check(false, false, 127, 0, 2);
    check(false, false, -128, -128, 2);
    pad.set(stick::DeadZone, 1000);
    pad.set(stick::Look, -1);
    pad.set(stick::Aim, 301);
    assert(pad.get(stick::DeadZone) == 40);
    assert(pad.get(stick::Look) == 25 && pad.get(stick::Aim) == 300);
    assert(pad.get(-1) == 0 && pad.get(stick::Count) == 0);
}

int main() {
    checkStick();
    struct Turn { float yaw, pitch, pitchMin, pitchMax; } t;
    assert(!controls::turn(1,0,0,0,t));
    assert(!controls::turn(1,0,NAN,0,t));
    assert(!controls::turn(INFINITY,0,1,1,t));
    assert(controls::turn(.5f,0,.02f,-.03f,t));
    assert(t.yaw == -.01f && t.pitch == -.015f);
    assert(controls::turn(1,0,-1,1,t) && t.yaw == .04f && t.pitch == .04f);
    assert(!controls::turn(1,1.45f,0,-1,t));
    assert(!controls::turn(1,-1.45f,0,1,t));
    assert(controls::turn(1,-1.44f,0,.1f,t) && std::abs(t.pitch-.01f) < 1e-6f);

    bool owned = false;
    for (int i = 0; i < 16; ++i) {
        bool held=i&1, press=i&2, low=i&4, allowed=i&8;
        assert(controls::changeCrouch(owned,false,held,press,low,allowed) == (press && allowed));
    }
    // Don't undo a script or a forced crouch. Once the user holds crouch,
    // keep trying on release if a low ceiling prevents standing.
    assert(!controls::changeCrouch(owned,true,false,false,true,true));
    assert(!controls::changeCrouch(owned,true,true,true,false,false));
    assert(controls::changeCrouch(owned,true,true,false,false,true));
    assert(!controls::changeCrouch(owned,true,true,false,true,true));
    assert(!controls::changeCrouch(owned,true,false,false,true,false));
    assert(controls::changeCrouch(owned,true,false,false,true,true));
    assert(controls::changeCrouch(owned,true,false,false,true,true));
    assert(!controls::changeCrouch(owned,true,false,false,false,true));
    assert(!controls::changeCrouch(owned,true,false,false,true,true));

    for (float margin : {0.f,38.4f,78.22222f,202.66667f}) {
        for (auto size : {Point{640,480},Point{2940,1912},Point{1000,1200},Point{3440,1440}}) {
            float scale = std::min(size.x / (640+2*margin),size.y / (margin ? 448:480));
            auto point=[&](float x,float y) {
                return logical({size.x/2+(x-320)*scale,size.y/2+(y-224)*scale},size.x,size.y,margin);
            };
            assert(pause(point(105,369),false)==0 && pause(point(541,369),false)==1);
            assert(pause(point(248,250),true)==0 && pause(point(388,250),true)==1);
            assert(pause(point(541,369),true)==-1);
            assert(!logical({0,0},size.x,size.y,margin).inside(0,0,640,448));
        }
    }
    assert(desk({69,211})==0 && desk({260,220})==2 && desk({601,183})==5);
    assert(desk({622,409})==-1 && options({386,218})==3);
    Inbox queue;
    float x, y;
    auto take=[&](int page){return queue.take(page,0,&x,&y);};
    assert(take(1)==None);
    queue.put(Move,{50,50},640,480);
    queue.put(Choose,{227,116},640,480);
    queue.put(Move,{30,60},640,480);
    assert(take(1)==Choose && x==227 && y==100);
    assert(take(1)==None);
    queue.put(Choose,{10,10},640,480);
    assert(take(2)==None);
    queue.put(Choose,{10,10},640,480);
    queue.put(None,{},0,0);
    assert(take(2)==None);
}
"""


class InteractionTests(unittest.TestCase):
    def test_input_policies_and_pointer_delivery(self):
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "checks"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-Wall",
                    "-Werror",
                    "-I",
                    ROOT / "apple",
                    "-x",
                    "c++",
                    "-",
                    "-o",
                    exe,
                ],
                text=True,
                input=CHECK,
                check=True,
            )
            subprocess.run([exe], check=True)

    def test_incomplete_replays_fail(self):
        for check in (
            input_check.gameplay,
            menu_check.validate,
            lambda s: mission_check.validate(s, "valid"),
            lambda s: mission_check.validate(s, "missing"),
            lambda s: input_check.latency(s, True),
        ):
            with self.assertRaises(ValueError):
                check("")


if __name__ == "__main__":
    unittest.main()
