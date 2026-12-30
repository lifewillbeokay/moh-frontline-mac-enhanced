#pragma once

#include <cstdint>

namespace mixer {
// The fraction is 0.16 fixed point. Adjacent PCM16 samples can differ by
// 65535, so the signed product needs 33 bits before the arithmetic shift.
inline int32_t interpolate(int32_t a, int32_t b, uint32_t fraction, bool enhanced) {
    const int64_t product = int64_t(b - a) * fraction;
    // Reproduce the old low word on Classic without signed overflow.
    return a + (enhanced ? int32_t(product >> 16) : (int32_t(product) >> 16));
}

// Route the mono rear return to stereo at -3 dB per side. This happens
// after the auxiliary return and before either limiter or hard clipping.
inline void downmix(int32_t* left, int32_t* right, const int32_t* rear, int count) {
    for (int i = 0; i < count; ++i) {
        const int32_t sample = int32_t((int64_t(rear[i]) * 23170) >> 15);
        left[i] += sample;
        right[i] += sample;
    }
}
} // namespace mixer
