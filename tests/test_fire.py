"""Exercise the game-side fire envelope independently of any disc or audio device."""

import subprocess
import tempfile
import unittest
from pathlib import Path


CHECK = r"""
#include "FireFade.hpp"
#include <cassert>

int main() {
    FireFade f;
    f.radius = 4;
    f.top = 2;
    f.bottom = -5;
    f.peak = 30000;
    int gain = 0;
    for (int n = 1; n <= 12; ++n) {
        int next = f.advance(1, 3, 0, 0);
        assert(next > gain && next <= f.peak);
        gain = next;
    }
    assert(gain == f.peak && !f.finished());
    f.leaving = true;
    for (int i = 0; i < 100; ++i) gain = f.advance(1, 0, -5.5f, 0);
    assert(gain == 15000 && !f.finished());
    auto saved = f;
    f.leaving = false;
    assert(f.advance(1, 3, 0, 0) > gain);
    assert(f.advance(5, 3, 0, 0) == f.peak);
    f.leaving = true;
    for (int i = 1; i <= 48; ++i) {
        int next = f.advance(1, 4 + i / 16.f, 0, 0);
        assert(next < f.peak && next >= 0 && next < (i == 1 ? f.peak : gain));
        gain = next;
    }
    assert(gain == 0 && f.finished());
    f = saved;
    assert(f.advance(1, 0, -5.5f, 0) == 15000);
    assert(f.advance(1, 0, -5.5f, 3) < 15000);
    assert(f.advance(24, 0, -5.5f, -6) == 0 && f.finished());
    f = saved;
    assert(f.advance(24, 0, 0, 0) == 0 && f.finished());
    f = saved;
    f.radius = 0;
    assert(f.advance(24, 0, 1, 0) == 0 && f.finished());
    f = {};
    assert(!f.leaving && !f.finished() && f.peak == 0);
}
"""


class FireTests(unittest.TestCase):
    def test_crossings(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "fire"
            include = Path(__file__).resolve().parents[1] / "apple"
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror", "-I", include,
                            "-x", "c++", "-", "-o", binary], input=CHECK, text=True, check=True)
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
