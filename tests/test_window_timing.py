"""Presentation must be measured at the drawable, independently of game time."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "scripts"))
from benchmark import NTSC
from window_check import presentations


def synthetic(*, drop=None, omit=None, skip=None):
    origin = 1_000_000
    rows = [f"[step] {origin + round(i * 1e6 / NTSC)} {i} 1" for i in range(1200)]
    # Replies need not arrive in submission order. The game timestamps,
    # nominal targets and measured display times are separate clocks.
    for i in reversed(range(1200)):
        if i == omit:
            continue
        now = origin + round(i * 1e6 / 60)
        frame = i * 1000 // 1001
        if frame == skip:
            frame -= 1
        actual = 0 if i == drop else now + 500
        rows.append(f"[screen] {i} {now} {now + 300} {actual} {frame} 0")
    return "\n".join(rows)


class WindowTimingTests(unittest.TestCase):
    def test_actual_presentation_follows_original_cadence(self):
        result = presentations(synthetic(), 1, 21)
        self.assertTrue(result["locked"])
        self.assertEqual(result["repeats"], 2)
        self.assertEqual(result["target_error_p99_ms"], 0.2)
        self.assertEqual(result["presented"], 1200)

    def test_dropped_drawable_despite_regular_callbacks(self):
        result = presentations(synthetic(drop=300), 1, 21)
        self.assertFalse(result["locked"])
        self.assertEqual(result["dropped"], 1)
        self.assertEqual(result["missed_refreshes"], 1)
        self.assertEqual(result["presented"], 1199)

    def test_hidden_window_never_passes_on_submissions_alone(self):
        trace = synthetic()
        occluded = []
        for row in trace.splitlines():
            fields = row.split()
            if fields[0] == "[screen]" and int(fields[1]) > 1100:
                fields[4] = "0"
            occluded.append(" ".join(fields))
        with self.assertRaisesRegex(ValueError, "visible"):
            presentations("\n".join(occluded), 1, 21)

    def test_missing_reply_and_skipped_game_frame(self):
        with self.assertRaisesRegex(ValueError, "Incomplete Metal"):
            presentations(synthetic(omit=300), 1, 21)
        result = presentations(synthetic(skip=500), 1, 21)
        self.assertFalse(result["locked"])
        self.assertEqual(result["skipped_ids"], 1)
        self.assertEqual(result["missed_refreshes"], 0)

    @unittest.skipUnless(sys.platform == "darwin", "Mach clock and kqueue timers")
    def test_absolute_deadlines(self):
        source = r"""
#include "apple/Deadline.hpp"
#include <cassert>
int main() {
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    const uint64_t ms = 1000000ull * tb.denom / tb.numer;
    FrameDeadline timer(true);
    const auto start = mach_absolute_time();
    timer.wait(start - 1);
    for (int i = 1; i < 20; ++i) {
        const auto deadline = start + i * ms;
        timer.wait(deadline);
        assert(mach_absolute_time() >= deadline);
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "deadline"
            subprocess.run(
                ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
                input=source, text=True, check=True, cwd=PROJECT,
            )
            subprocess.run([exe], check=True, timeout=5)
