#pragma once

#include <algorithm>

namespace framing {
// GX copies whole groups of 16 pixels. Only the texture needs this alignment.
// Use the requested ratio for the camera, sprite space and Metal presentation.
constexpr double aspect(int stride) {
    switch (stride) {
        case 720: return 16.0 / 10;
        case 800: return 16.0 / 9;
        case 1040: return 21.0 / 9;
        default: return 4.0 / 3;
    }
}

constexpr float scale(int stride) {
    // Classic shows 448 active lines of a 480-line signal. Match its
    // square pixels when the wide viewport fills the available height.
    return stride == 640 ? 1.0f : static_cast<float>(aspect(stride) * 448 / 640);
}

constexpr float hudOffset(float margin, bool centered) {
    return centered ? 0.0f : margin;
}

struct Viewport {
    double width, height;
};

inline Viewport fit(double width, double height, int stride) {
    const double ratio = aspect(stride);
    const double imageWidth = std::min(width, height * ratio);
    return {imageWidth, imageWidth / ratio};
}

constexpr bool useFog(bool wide, unsigned r, unsigned g, unsigned b) {
    return wide && r >= 224 && g <= 32 && b >= 224;
}
} // namespace framing
