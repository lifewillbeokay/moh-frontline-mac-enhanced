"""Run synthetic audio clocks and output callbacks without a Mac audio device."""

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include "AudioTiming.hpp"
#include <cassert>
#include <cmath>
#include <initializer_list>

int main() {
    mixer::MixQueue queue;
    // A tick nested inside the aux callback and a burst of late ticks.
    for (int count : {1, 2, 5, 9, 16, 30, 50}) {
        assert(queue.begin(true));
        for (int i = 1; i < count; ++i) assert(!queue.begin(true));
        for (int i = 1; i < count; ++i) {
            assert(queue.finish());
            assert(queue.begin(false));
        }
        assert(!queue.finish());
        assert(!queue.begin(false));
    }

    // A new timer interrupt wins the race with a queued retry.
    assert(queue.begin(true));
    assert(!queue.begin(true));
    assert(queue.finish());
    assert(queue.begin(true));
    assert(!queue.begin(false));
    assert(queue.finish());
    assert(queue.begin(false));
    assert(!queue.finish());
    assert(!queue.begin(false));

    // Save restore, teardown or replacement cancels any work in flight.
    assert(queue.begin(true));
    assert(!queue.begin(true));
    queue = {};
    assert(!queue.begin(false));
    assert(queue.begin(true));
    assert(!queue.finish());

    // Simulate exhaustion and refill, including partial and exact pulls.
    for (unsigned frames : {32, 64, 128, 256, 341, 512, 1024, 1600, 2048}) {
        for (unsigned extra : {0, 1, 63, 64, 127, 512}) {
            mixer::OutputRamp ramp;
            const unsigned initial = ramp.prime(1600, frames, 8000);
            assert(initial >= 1600 && initial >= frames + 320);
            unsigned queued = initial + extra;
            float previous = 1;
            while (previous != 0) {
                const unsigned take = ramp.begin(queued, frames, ramp.prime(1600, frames, 8000));
                assert(take && take <= queued && take <= frames);
                for (unsigned i = 0; i < take; ++i) {
                    const float gain = ramp.gain(take - i - 1);
                    if (queued - take >= 64) assert(gain == 1);
                    assert(gain >= 0 && gain <= previous && previous - gain <= 1.f / 64);
                    previous = gain;
                }
                queued -= take;
            }
            assert(queued < 64);
            // An exact refill at the device rate must not produce a fade
            // on every callback. Wait for a reserve, then resume once.
            const unsigned resume = ramp.prime(1600, frames, 8000);
            assert(resume == frames + 320);
            assert(ramp.begin(queued + frames, frames, resume) == 0);
            for (int pull = 0; pull < 100; ++pull) {
                const unsigned take = ramp.begin(resume, frames, ramp.prime(1600, frames, 8000));
                assert(take == frames);
                for (unsigned i = 0; i < take; ++i) {
                    const float gain = ramp.gain(take - i - 1);
                    assert(gain >= previous && gain - previous <= 1.f / 64);
                    previous = gain;
                }
            }
            assert(previous == 1);
            assert(ramp.prime(1600, frames, 8000) == initial);
            ramp = {};
            assert(ramp.gain(0) == 1);
        }
    }
}
"""


class AudioTimingTests(unittest.TestCase):
    def test_mixer_and_device_clocks(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "audio"
            subprocess.run(
                ["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2", "-I", ROOT / "apple",
                 "-x", "c++", "-", "-o", exe],
                input=CHECK, text=True, check=True,
            )
            subprocess.run([exe], check=True)
