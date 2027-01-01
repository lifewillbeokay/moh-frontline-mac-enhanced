"""Exercise the game-side fire envelope independently of any disc or audio device."""

import unittest

from native import check_cpp

CHECK = r"""
#include "LoopFade.hpp"
#include <cassert>

int main() {
    const uint32_t single[] = {1, 67};
    const uint32_t compound[] = {2, 51, 67};
    const uint32_t reordered[] = {3, 67, 51, 52};
    const uint32_t enter[] = {2, 52, 66};
    const uint32_t empty[] = {0, 67};
    assert(LoopFade::contains(single, 67));
    assert(LoopFade::contains(compound, 67));
    assert(LoopFade::contains(reordered, 67));
    assert(!LoopFade::contains(enter, 67));
    assert(!LoopFade::contains(empty, 67));
    assert(!LoopFade::contains(nullptr, 67));

    LoopFade f;
    f.radius = 4;
    f.top = 2;
    f.bottom = -5;
    f.peak = 30000;
    // Short cylinders keep their original distance loss. For a large
    // fire the bank must stay audible until the envelope releases it.
    assert(f.mixerDistance(7, 10) == 70);
    LoopFade large = f;
    large.radius = 10;
    assert(large.mixerDistance(3, 10) == 30);
    assert(large.mixerDistance(5, 10) == 50);
    assert(large.mixerDistance(12, 5) == 60);
    float previous = 50;
    for (int i = 1; i <= 80; ++i) {
        float next = large.mixerDistance(5 + i * .1f, 10);
        assert(next > previous && next < 85);
        previous = next;
    }
    large.radius = -1;
    assert(large.mixerDistance(10, 10) == 100);
    large.leaving = true;
    large.phase = LoopFade::full;
    assert(large.advance(24, 0, 0, 0) == 0 && large.finished());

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
    def test_crossings(self) -> None:
        check_cpp(CHECK)


if __name__ == "__main__":
    unittest.main()
