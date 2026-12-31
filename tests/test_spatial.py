"""Check the real macOS spatial unit without a device, game, or microphone."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include <AudioToolbox/AudioToolbox.h>
#include <cassert>
#include <chrono>

// Force one render failure after successful setup.
static bool simulateFailure;
static auto render = AudioUnitRender;
#define AudioUnitRender(...) (simulateFailure ? kAudio_ParamError : render(__VA_ARGS__))
#include "Spatial.hpp"
#undef AudioUnitRender

using mixer::Headphones;
using mixer::Direction;
using Clock = std::chrono::steady_clock;

int main() {
    Headphones h;
    assert(!h.enabled() && !h.begin());
    assert(h.enable(true));
    assert(h.begin());
    Direction last{};
    Headphones::Bus main{};
    h.direct()[1][159] = 14000;
    h.add(0x4000, last);
    h.finish(main);
    assert(last.positioned && last.angle == 0x4000);
    // A restore discards audio from the previous timeline.
    h.reset();
    assert(h.begin());
    std::memset(main, 0, sizeof(main));
    h.finish(main);
    for (auto& channel : main)
        for (int x : channel) assert(x == 0);

    Direction moving[48]{};
    constexpr int blocks = 1200;
    double times[blocks];
    int64_t energy[2]{};
    for (int step = 0; step < blocks; ++step) {
        std::memset(main, 0, sizeof(main));
        auto start = Clock::now();
        assert(h.begin());
        for (int i = 0; i < 48; ++i) {
            auto& voice = h.direct();
            voice[i % 3][(step * 7 + i * 11) % 160] = i % 2 ? -1500 : 1500;
            h.add(uint16_t(step * 149 + i * 1365), moving[i]);
        }
        h.finish(main);
        times[step] = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
        for (int c = 0; c < 2; ++c)
            for (int x : main[c]) energy[c] += int64_t(x) * x;
        for (int x : main[2]) assert(x == 0);
    }
    assert(energy[0] && energy[1]);
    std::sort(times, times + blocks);
    printf("48 moving voices, 5 ms blocks, median %.0f us, p99 %.0f us, max %.0f us\n",
           times[blocks / 2], times[blocks * 99 / 100], times[blocks - 1]);

    assert(h.begin());
    std::memset(main, 0, sizeof(main));
    main[0][1] = 900;
    h.direct()[0][1] = -150;
    h.add(0xc000, last);
    h.direct()[2][2] = 500;
    h.add(0x8000, last);
    simulateFailure = true;
    h.finish(main);
    assert(main[0][1] == 750 && main[2][2] == 500);
    assert(!h.enabled() && !h.begin());
    simulateFailure = false;
    assert(h.enable(true) && h.begin());
    h.finish(main);
    assert(h.enable(false) && !h.begin());
}
"""


@unittest.skipUnless(sys.platform == "darwin", "Apple Spatial Mixer requires macOS")
class SpatialTests(unittest.TestCase):
    def test_headphone_reset_stress_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "spatial"
            subprocess.run(
                ["clang++", "-std=c++20", "-O3", "-I", ROOT / "apple", "-x", "c++", "-",
                 "-framework", "AudioToolbox", "-o", binary], text=True, input=CHECK, check=True,
            )
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
