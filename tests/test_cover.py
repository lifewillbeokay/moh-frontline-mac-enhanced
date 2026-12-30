"""Run the geometry and scope checks without disc data."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cover_check import validate
from smoke import validate_filter

CHECK = r"""
#include "Cover.hpp"
#include <cassert>
#include <initializer_list>
#include <limits>

struct P { float x, y, z; };
int main() {
    using namespace cover;
    assert(eligible(true, false, true, 4));
    assert(!eligible(false, false, true, 4)); // Classic
    assert(!eligible(true, true, true, 4));   // split screen
    assert(!eligible(true, false, true, 3));  // player
    assert(!eligible(true, false, true, 6));  // ally
    assert(!eligible(true, false, false, 10)); // grenade
    assert(heldEnemy(2, 2, true) && heldEnemy(2, 13, true));
    assert(!heldEnemy(2, 2, false)); // mounted
    assert(!heldEnemy(1, 2, true) && !heldEnemy(2, 5, true));
    assert(!heldEnemy(2, 23, true)); // vehicle
    assert(pairIndex(-1) == -1 && pairIndex(29) == -1);
    assert(pairIndex(0) == 10 && pairIndex(2) == 12 && pairIndex(8) == 40);
    for (int i=0; i<29; ++i)
        assert(pairIndex(i) >= 0 && pairIndex(i) < 435);
    for (int sign : {-1,1}) {
        assert(visitPlane(sign,-sign,false) && visitPlane(sign,-sign,true));
        assert(!visitPlane(sign,0,false) && !visitPlane(0,sign,false));
        assert(visitPlane(sign,0,true) && visitPlane(0,sign,true));
        assert(!visitPlane(sign,sign,true));
    }
    assert(!visitPlane(0,0,true));

    // A planar wall normal to the gun at varying angles and distances.
    // A shot starting at the uncorrected muzzle travels away from this wall.
    for (int angle=0; angle<360; ++angle) {
        const float radians=angle * 0.0174532925f;
        const float dx=std::cos(radians), dy=std::sin(radians);
        for (int mm=10; mm<=1000; mm+=10) {
            const float distance=mm/1000.f;
            P base{0,0,0}, muzzle{dx,dy,1.4f};
            auto wall=[&](P start, P end, float length) {
                assert(start.z == end.z && start.z == 1.4f);
                assert(std::abs(length-1) < 0.00001f);
                return distance;
            };
            assert(retract(base,muzzle,wall));
            const float projection=dx*muzzle.x+dy*muzzle.y;
            assert(projection < distance && projection >= 0 && muzzle.z == 1.4f);
            assert(std::abs(projection - std::fmax(0.f,distance-0.02f)) < 0.00001f);
        }
    }
    for (float t : {-1.f, 0.f, 1.01f, std::numeric_limits<float>::quiet_NaN()}) {
        P tip{1,0,1};
        assert(!retract(P{0,0,0},tip,[t](P,P,float){return t;}));
        assert(tip.x==1 && tip.y==0 && tip.z==1);
    }
    for (P tip : {P{0,0,1}, P{2.1f,0,1}, P{1,0,3}, P{NAN,0,1}}) {
        assert(!retract(P{0,0,0},tip,[](P,P,float){assert(false);return 0.5f;}));
    }
}
"""


class CoverTests(unittest.TestCase):
    def test_filter_requires_world_sampler(self):
        world = "[check] sampler bin=1 af=16 ready=1"
        validate_filter(world, 16)
        validate_filter("", 1)
        for signal in (
            "",
            world.replace("ready=1", "ready=0"),
            world.replace("af=16", "af=4"),
            world.replace("bin=1", "bin=2"),
            world + "\n" + world.replace("bin=1", "bin=0"),
        ):
            with self.subTest(signal=signal), self.assertRaises(ValueError):
                validate_filter(signal, 16)
        with self.assertRaises(ValueError):
            validate_filter(world, 1)

    def test_replay_requires_live_shots_and_control(self):
        for enabled in (False, True):
            tag = int(enabled)
            x = "0.4400" if enabled else "1.0000"
            lines = [
                "[check] player shot",
                "[check] classic=1 scale=1 aa=1 frame=720x448",
                f"[probe] checked={tag} moved=0",
                f"[door] mode=0 x={x} hit={tag}",
                *(f"[door] mode={i} x=1.0000 hit=0" for i in range(1, 5)),
                f"[wall] hit={tag}",
                f"[plane] tag={tag} cross=1 end={tag} start={tag} miss=0 parallel=0",
            ]
            log = "\n".join(lines)
            self.assertEqual(validate(log, enabled, 1), (tag, 0))
            for signal in lines:
                with self.subTest(missing=signal), self.assertRaises(ValueError):
                    validate(log.replace(signal, ""), enabled, 1)
            if not enabled:
                for extra in ("[probe] checked=1 moved=0", "[probe] checked=0 moved=1"):
                    with self.assertRaises(ValueError):
                        validate(log + "\n" + extra, False, 1)

    def test_geometry_and_shooter_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "cover"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    ROOT / "apple",
                    "-x",
                    "c++",
                    "-",
                    "-o",
                    exe,
                ],
                input=CHECK,
                text=True,
                check=True,
            )
            subprocess.run([exe], check=True)
