"""Exercise the same fixed-point operations as the Mac mixer with synthetic PCM."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include "Mixer.hpp"
#include <cassert>
#include <cmath>
#include <initializer_list>

int main() {
    for (int a : {-32768, -31241, -1, 0, 1, 14751, 32767}) {
        for (int b : {-32768, -31241, -1, 0, 1, 14751, 32767}) {
            for (unsigned f = 0; f < 65536; ++f) {
                const double ref = std::floor((a * (65536.0 - f) + b * double(f)) / 65536.0);
                assert(mixer::interpolate(a, b, f, true) == ref);
                const int64_t product = int64_t(b - a) * f;
                if (product >= INT32_MIN && product <= INT32_MAX)
                    assert(mixer::interpolate(a, b, f, false) == ref);
            }
        }
    }
    assert(mixer::interpolate(-31241, 14751, 52640, false) == -59836);
    assert(mixer::interpolate(-31241, 14751, 52640, true) == 5700);

    // Silence, both polarities, a sum above PCM16 and a bus above 32-bit
    // product range. The output stage does the final clip.
    int32_t l[] = {17, 10000, -5, 0, 1}, r[] = {-33, 0, 7, 0, 2};
    const int32_t rear[] = {0, 32768, -32768, 131072, -1};
    mixer::downmix(l, r, rear, 5);
    assert(l[0] == 17 && r[0] == -33);
    assert(l[1] == 33170 && r[1] == 23170);
    assert(l[2] == -23175 && r[2] == -23163);
    assert(l[3] == 92680 && r[3] == 92680);
    assert(l[4] == 0 && r[4] == 1);
}
"""


class MixerTests(unittest.TestCase):
    def test_fixed_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "mixer"
            subprocess.run(
                ["c++", "-std=c++17", "-O2", "-I", ROOT / "apple", "-x", "c++",
                 "-", "-o", exe], input=CHECK, text=True, check=True,
            )
            subprocess.run([exe], check=True)
