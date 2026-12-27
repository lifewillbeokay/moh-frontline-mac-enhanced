#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>

// The mouse is already scaled by the player's current field of view.
// Apply the requested multiplier once, after zoom and before the rate cap.
class LookTuning {
    std::atomic<float> aim{1.0f}, scope{1.0f};

    static float checked(float value) {
        return std::isfinite(value) ? std::clamp(value, 0.25f, 2.0f) : 1.0f;
    }

public:
    void set(float aimed, float scoped) {
        aim.store(checked(aimed), std::memory_order_relaxed);
        scope.store(checked(scoped), std::memory_order_relaxed);
    }

    float scale(bool zoomed, bool scoped, bool mounted) const {
        if (!zoomed || mounted)
            return 1.0f;
        return (scoped ? scope : aim).load(std::memory_order_relaxed);
    }
};
