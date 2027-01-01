"""Check the shared direct-send filter without the game or a sound device."""

import unittest

from native import check_cpp

CHECK = r"""
#include "SoftwareBlock.hpp"
#include <cassert>
#include <cstdio>
using mixer::Muffle;

static double level(int hz) {
    Muffle filter;
    filter.set(0, true);
    double in = 0, out = 0;
    for (int i = 0; i < 32000; ++i) {
        int x = int(24000 * std::sin(i * hz * (6.283185307179586 / 32000))), y;
        assert(filter.dry(&x, &y, 1) == &y);
        in += x*x;
        out += y*y;
    }
    return 10 * std::log10(out / in);
}

int main() {
    double bass = level(125), treble = level(8000);
    std::printf("Occluded dry send at 125 Hz / 8 kHz  %.2f / %.2f dB\n", bass, treble);
    assert(-8.1 < bass && bass < -7.9 && -22.1 < treble && treble < -21.7);
    mixer::SoftwareBlock block{};
    Muffle continuous;
    float input[160], output[160];
    for (int i = 0; i < 160; ++i) input[i] = i + .75f;
    assert(block.dry(0, input, 160) == input);
    assert(block.dry(-1, input, 160) == input);
    auto& filter = block.filters[0];
    filter.set(1, true);
    continuous.set(1, true);
    continuous.dry(input, output, 160);
    // The software mixer can split one block into an attack and a steady segment.
    assert(!std::memcmp(block.dry(0, input, 16), output, 16*sizeof(float)));
    assert(!std::memcmp(block.dry(0, input+16, 144), output+16, 144*sizeof(float)));
    assert(block.dry(1, input, 160) == input && input[159] == 159.75f);
    for (int i = 1; i <= 4; ++i) {
        filter.set(1, false);
        block.dry(0, input, 160);
        assert(filter.amount == 640 - i*160);
    }
    assert(block.dry(0, input, 160) == input);
    filter.set(1, true);
    block.dry(0, input, 160);
    assert(filter.amount == 160);
    // A new local sound on the same slot must bypass on its very first sample.
    filter.set(2, false);
    assert(filter.low == 0 && block.dry(0, input, 160) == input);
}
"""


class OcclusionTests(unittest.TestCase):
    def test_dry_send(self) -> None:
        check_cpp(CHECK)
