"""Check the spatial envelope without booting a stage."""

import unittest

from native import check_cpp


class AmbientTests(unittest.TestCase):
    def test_cylinder(self) -> None:
        check_cpp(r"""
#include "LoopFade.hpp"
#include <cassert>
int main() {
    LoopFade loop{26000, 17, 4, 2, -5};
    loop.region = LoopFade::Region::Cylinder;
    assert(loop.ambient() && !loop.isFire() && !loop.finished());
    assert(loop.cylinder(1, 0, 0) == 1);
    assert(loop.cylinder(0, -3, 0) == .5f);
    assert(loop.cylinder(0, 4, 0) == 0);
    assert(loop.cylinder(0, 1, 2) == 0 && loop.cylinder(0, 1, -5) == 0);
    assert(loop.cylinder(0, 1, 1.5f) == .5f);
    loop.radius = 30;
    float previous = 1;
    for (int i = 0; i <= 310; ++i) {
        const float r = i * .1f;
        const float gain = loop.cylinder(r, 0, 0);
        assert(gain <= previous && gain >= 0);
        assert(gain == loop.cylinder(0, -r, 0));
        assert(r < 30 ? gain > 0 : gain == 0);
        previous = gain;
    }
    // The cart passes just outside the original mixer cutoff.
    assert(LoopFade::soften(13.36f * 7, 30 * 7) < 85);
    assert(LoopFade::soften(49, 30 * 7) == 49);
    assert(LoopFade::soften(60, 65) == 60);
}
""")

    def test_box(self) -> None:
        check_cpp(r"""
#include "LoopFade.hpp"
#include <cassert>
int main() {
    LoopFade loop{15000, 1, 12.5f, 7.5f, -2};
    loop.region = LoopFade::Region::Box;
    assert(loop.ambient() && !loop.isFire());
    assert(loop.box(0, 0, 0) == 1);
    assert(loop.box(11, 0, 0) == .5f && loop.box(-11, 6, 0) == .5f);
    assert(loop.box(0, -7.5f, 0) == 0 && loop.box(12.5f, 0, 0) == 0);
    assert(loop.box(0, 0, -2) == 0 && loop.box(0, 0, 7.5f) == 0);
    assert(loop.box(0, 0, -1.5f) == .5f && loop.box(0, 0, 6) == .5f);
    const uint32_t enter[] = {2, 52, 71};
    const uint32_t leave[] = {2, 167, 51};
    assert(LoopFade::contains(enter, 71) && LoopFade::contains(leave, 167));
    assert(!LoopFade::contains(leave, 67));
}
""")


if __name__ == "__main__":
    unittest.main()
