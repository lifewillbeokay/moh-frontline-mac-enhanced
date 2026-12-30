"""Deterministic traces exercise the same deadline picker and report as the game."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "scripts"))
from benchmark import NTSC, analyze, copy_fixture, measure
from particle_check import validate as check_turn


def synthetic(rate, *, skip=None, speed=1):
    # One whole second of display callbacks per 'rate', with 1000 NTSC
    # simulation steps per 1001 host frames at 60 Hz.
    events = []
    last = 0
    for tick in range(1, 1200):
        if tick == skip:
            continue
        when = round(tick * 1e6 / NTSC)
        events.append(f"[step] {when} {tick} {(tick - last) * speed}")
        last = tick
    for frame in range(20 * rate):
        tick = frame * 60000 // (1001 * rate)
        if tick == skip:
            tick -= 1
        events.append(f"[show] {round(frame * 1e6 / rate)} {tick} 0")
    return "\n".join(events)


class PerformanceTests(unittest.TestCase):
    def test_refresh_independence(self):
        base = measure(synthetic(60), 0, 20, 60)
        double = measure(synthetic(120), 0, 20, 120)
        for metric in ("ticks", "retraces", "updates_hz", "speed_percent"):
            self.assertEqual(base[metric], double[metric])
        self.assertEqual(base["speed_percent"], 100)
        self.assertEqual(base["combined_steps"], 0)
        self.assertEqual(base["repeats"], 2)
        self.assertAlmostEqual(double["distinct_fps"], NTSC, delta=0.06)
        self.assertGreater(double["repeats"], 1199)
        self.assertEqual(double["callbacks_hz"], 120)

    def test_stall_and_clock_faults_are_separate(self):
        data = synthetic(60, skip=501)
        result = measure(data, 0, 20, 60)
        self.assertEqual(result["combined_steps"], 1)
        self.assertEqual(result["speed_percent"], 100)
        self.assertEqual(result["repeats"], 3)
        self.assertGreater(result["max_ms"], 33)
        with self.assertRaisesRegex(ValueError, "drift"):
            measure(synthetic(60, speed=2), 0, 20, 60)
        with self.assertRaisesRegex(ValueError, "fractional"):
            measure(synthetic(60, speed=0.5), 0, 20, 60)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            measure(data, 0, 21, 60)
        with self.assertRaisesRegex(ValueError, "callbacks"):
            measure(data, 0, 20, 120)
        with self.assertRaisesRegex(ValueError, "Blank"):
            measure(data.replace("[show] 0 0 0", "[show] 0 0 1"), 0, 20, 60)

    def test_comparison_needs_proof_of_native_rendering_and_pixel_match(self):
        trace = """[bench] meshes=1 lighting=0 replay=0
[check] Metal samples=1
[check] opened 6_1
[check] classic=1 scale=1 aa=1 frame=720x448 visible=10 playing=1
[check] classic=1 scale=1 aa=1 frame=720x448 visible=20 playing=1
[perf] native: 5 draws
[particles] Metal instances=12 compare=1
[nativeverify] 300 frame copies compared, 0 differed
"""
        self.assertEqual(
            analyze(trace, "metal", "parity", 60), {"matching_copies": 300}
        )
        with self.assertRaisesRegex(ValueError, "profile load"):
            analyze(trace, "metal", "parity", 60, True)
        analyze("[bench] profile load=1\n" + trace, "metal", "parity", 60, True)
        for broken in [
            trace.replace("5 draws", "0 draws"),
            trace.replace("instances=12", "instances=0"),
            trace.replace("compare=1", "compare=0"),
            trace.replace("0 differed", "1 differed"),
            trace + "[nativeverify] copy 301: 1 pixel",
            trace.replace("replay=0", "replay=1"),
        ]:
            with self.assertRaises(ValueError):
                analyze(broken, "metal", "parity", 60)

    def test_particle_turn_needs_movement_and_exact_picture(self):
        trace = """[check] opened 6_2
[particles] turned 300 emitters
[check] classic=1 scale=3 aa=1 frame=2160x1344 visible=710 playing=1
[nativeverify] 600 frame copies compared, 0 differed
"""
        self.assertEqual(check_turn(trace, 3, 1), 600)
        for problem in (
            trace.replace("turned", "idle"),
            trace.replace("aa=1", "aa=4"),
            trace.replace("600 frame", "100 frame"),
            trace.replace("0 differed", "1 differed"),
            trace + "[nativeverify] copy 611: 1 pixel",
        ):
            with self.assertRaises(ValueError):
                check_turn(problem, 3, 1)

    def test_card_copy_is_private_and_header_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            card = root / "slot"
            card.mkdir()
            data = bytearray(16448)
            data[:6] = b"GMFE69"
            data[8:17] = b"MOHFLx000"
            data[57] = 2
            original = root / "save.gci"
            for bad in (
                data[:-1],
                data + b"!",
                b"GMFP69" + data[6:],
                data[:57] + b"\x03" + data[58:],
            ):
                original.write_bytes(bad)
                with self.assertRaises(ValueError):
                    copy_fixture(original, card)
            original.write_bytes(data)
            self.assertEqual(copy_fixture(original, card), "000")
            (card / "fixture.gci").write_bytes(b"changed")
            self.assertEqual(original.read_bytes(), data)

    def test_display_phase_under_jitter(self):
        cpp = r"""
#include "apple/Pacing.hpp"
#include <cassert>
#include <cmath>
struct Frame {
    bool black = false, nextBlack = false;
    int xfb = 1, nextXfb = 2;
    double nextLatchTime = 0;
};
int main() {
    constexpr double vi = 1001.0 / 60000.0;
    for (int hz : {60, 120}) {
        DisplayPhase phase;
        int previous = -1, changes = 0, rawChanges = 0, lastRaw = -1;
        for (int i = 0; i < hz*120; ++i) {
            const double sample = 10 + double(i)/hz;
            const double wake = sample + 0.00035 * std::sin(i * 1.79);
            const double delay = 0.0008 + 0.0006 * std::cos(i * 2.87);
            const int latched = int((wake-delay)/vi);
            Frame f;
            f.nextLatchTime = (latched + 1)*vi;
            // Renderer finishes 9 ms into a tick. It may miss that deadline
            // in the real benchmark, where only a ready texture can be used.
            if (wake < latched*vi + 0.009) f.nextXfb = 0;
            const double cutoff = phase.cutoff(sample + 1.0/hz, wake);
            const int choice = latched + DisplayPhase::queued(f, cutoff);
            if (i) {
                assert(choice == previous || choice == previous+1);
                changes += choice != previous;
                rawChanges += latched != lastRaw;
            }
            previous=choice;
            lastRaw=latched;
        }
        assert(std::abs(changes - 120/vi) < 2);
        if (hz == 60) assert(changes > rawChanges);
    }
    // Metal occasionally moves the next target ~130 us forward. If
    // the last cutoff just missed tick N, we must not jump to N + 1.
    DisplayPhase phase;
    const double lead = 0.050;
    const double start = 10.0;
    const double first = phase.cutoff(start, start - lead);
    Frame f;
    f.nextLatchTime = first + 0.000050;
    assert(!DisplayPhase::queued(f, first));
    f.nextLatchTime += vi;
    const double corrected = start + 1.0/60 + 0.000130;
    const double second = phase.cutoff(corrected, corrected - lead);
    assert(!DisplayPhase::queued(f, second));
    // Catch up at once after a missed callback or a refresh mode switch.
    const double late = corrected + 2.0/60;
    assert(std::abs(phase.cutoff(late, late - lead) - (late - lead + 0.002)) < 1e-9);
    const double changed = late + 1.0/120;
    assert(std::abs(phase.cutoff(changed, changed - 0.020) - (changed - 0.018)) < 1e-9);

    f.nextLatchTime = 3;
    assert(!DisplayPhase::queued(f,2.999));
    assert(DisplayPhase::queued(f,3));
    f.black = true;
    assert(!DisplayPhase::queued(f,3));
    f.black = false; f.nextBlack = true;
    assert(!DisplayPhase::queued(f,3));
    f.nextBlack = false; f.nextXfb = f.xfb;
    assert(!DisplayPhase::queued(f,3));
    f.nextXfb = 0;
    assert(!DisplayPhase::queued(f,3));
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "cadence"
            subprocess.run(
                ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
                cwd=PROJECT,
                text=True,
                input="#include <initializer_list>\n" + cpp,
                check=True,
            )
            subprocess.run([exe], check=True, cwd=tmp)


if __name__ == "__main__":
    unittest.main()
