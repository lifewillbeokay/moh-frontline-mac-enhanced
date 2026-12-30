"""Exercise the production companion policy without a game image."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "scripts"))
from companion_check import validate

CHECK = r"""
#include "Companion.hpp"
#include <cassert>
using namespace companion;

int main() {
    assert(roaming("AlliedSoldier_A", 17) && roaming("AlliedBuddy", 13));
    for (auto* name : {"Kelso", "Jeep_Driver", "AlliedSoldier_DeadGuy", "SoldierA_Roamer"})
        assert(!roaming(name, 14));
    for (int order : {0, 11, 41, 56, 58, 76, 81}) assert(!roaming("AlliedSoldier_A", order));
    const XY p{}, a{1.40f, 0}, forward{1, 0};
    auto open = [](XY, XY){ return true; };
    auto never = [](XY, XY){ assert(false); return false; };

    // Simulation time controls recovery regardless of presentation rate.
    for (float dt : {.5f, 1.f, 2.f, 3.f, 6.f}) {
        for (int angle = 0; angle < 360; ++angle) {
            float t = angle * .01745329252f;
            const XY axis{std::cos(t), std::sin(t)};
            Recovery r;
            XY here = axis * 1.4f;
            for (float ticks=dt; ticks<75; ticks+=dt)
                assert(!r.update(dt,p,here,axis,true,never).squared());
            auto v = r.update(dt,p,here,axis,true,open);
            assert(v.squared() > 0 && v.squared() <= .000901f);
            for (int i=0; i<150; ++i) {
                here = here + v * dt;
                assert(here.squared() >= 1.399f * 1.399f);
                v = r.update(dt,p,here,axis,false,open);
            }
            assert(std::fabs(here.dot({-axis.y,axis.x})) > 1.45f);
            assert(!r.remaining);
        }
    }
    for (XY input : {XY{}, XY{.2f,0}, XY{-1,0}, XY{0,1}}) {
        Recovery r;
        for (int i=0; i<300; ++i) assert(!r.update(1,p,a,input,true,never).squared());
    }
    Recovery r;
    for (int i=0; i<600; ++i) {
        // Sustained movement, then intermittent contact, must not build up a stall.
        XY offset{i*.01f,0};
        assert(!r.update(1,p+offset,a+offset,forward,true,never).squared());
    }
    for (int i=0; i<600; ++i)
        assert(!r.update(1,p,a,forward,i%64!=0,never).squared());
    r = {};
    int probes=0;
    auto wall = [&](XY,XY){ ++probes; return false; };
    for (int i=0; i<900; ++i) assert(!r.update(1,p,a,forward,true,wall).squared());
    assert(probes>0 && probes<=14 && r.attempts==2);

    auto stall = [&] {
        r = {};
        for (int i=0; i<74; ++i) assert(!r.update(1,p,a,forward,true,never).squared());
    };
    stall();
    auto oneSide = [](XY,XY q){ return q.y < 0; };
    assert(r.update(1,p,a,forward,true,oneSide).y < 0);
    // Moving obstruction or a change of intent cancels the next step.
    assert(!r.update(1,p,a,forward,false,wall).squared());
    stall();
    assert(r.update(1,p,a,forward,true,open).y > 0);
    assert(!r.update(1,p,a,{-1,0},true,never).squared());
    // Jambs block both sides. First walk out, then across. Check both legs.
    stall();
    auto jambs = [](XY start, XY q){ return q.y == 0 || start.x > 2; };
    XY here = a;
    for (int i=0; i<90; ++i) {
        here = here + r.update(1,p,here,forward,i==0,jambs);
        assert(here.x > 2 || here.y == 0);
    }
    assert(here.y > 1.45f);
    stall();
    auto deadEnd = [](XY, XY q){ return q.y == 0; };
    assert(!r.update(1,p,a,forward,true,deadEnd).squared());
    stall();
    auto tight = [](XY, XY q){ return std::fabs(q.y) < .9f; };
    assert(r.update(1,p,a,forward,true,tight).y > 0 && r.goal.y < .9f);
    stall();
    assert(!r.update(1,p,a,{0,1},true,never).squared());
    stall();
    assert(!r.update(1,p,a,forward,false,never).squared());
}
"""


class CompanionTests(unittest.TestCase):
    def test_replay_requires_parity_and_real_contact(self):
        def trace(recover):
            lines = ["[state] spawn 100 1", "[step] 0 0 1"]
            for tick in range(1, 3740):
                moved = recover and tick > 3609
                x = -1 if moved else 1.4
                lines.append(f"[state] tick {tick} {x} 0 0 100 6 15 80 3 5 0")
                if tick >= 3500:
                    touch = int(3535 <= tick and not moved)
                    lines.append(f"[door] {tick} 1 {x} 0 0 {int(moved)} {touch}")
                    active = int(recover and 3609 <= tick < 3650)
                    lines.append(f"[yield] {tick} {active} 90")
            return "\n".join(lines)

        control, fixed = trace(False), trace(True)
        validate(control, fixed)
        for source, change in (
            ("[door] 3590 1 1.4 0 0 0 1", "[door] 3590 1 1.4 0 0 0 0"),
            ("tick 3200 1.4", "tick 3200 2.4"),
            ("tick 3700 -1 0 0 100", "tick 3700 -1 0 0 90"),
            ("[state] spawn 100", "[state] spawn 101"),
        ):
            with self.assertRaises(ValueError):
                validate(control, fixed.replace(source, change))

    def test_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "check"
            subprocess.run(
                ["c++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                 "-I", ROOT / "apple", "-x", "c++", "-", "-o", binary],
                input=CHECK, text=True, check=True,
            )
            subprocess.run([binary], check=True)
