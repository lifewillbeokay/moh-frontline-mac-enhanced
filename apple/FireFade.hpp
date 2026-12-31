#pragma once

#include <cmath>

// One envelope per scheduled fire. The game still owns the trigger, sound
// selection, normal distance loss and pan. Nothing here calls the script VM.
struct FireFade {
    static constexpr int full = 48;
    int peak = 0;
    int ownerID = -1;
    float radius = 0, top = 0, bottom = 0;
    int phase = 0;
    bool leaving = false;

    // A lit fire can carry three more world units beyond a proximity exit.
    // An explicit stop inside the cylinder (or a different kind of trigger)
    // gets a short time fade only. Do not hold a loop across floors.
    int target(float x, float y, float z) const {
        if (!leaving) return full;
        if (!radius || z > top || z < bottom) return 0;
        const float gap = std::sqrt(x * x + y * y) - radius;
        if (gap < 0 || gap >= 3.f) return 0;
        return full - int(gap * (full / 3) + 0.5f);
    }

    // 12 updates to full gain. Limit the release speed for large steps,
    // teleports and changes in height. Re-entry reverses from this phase.
    int advance(int frames, float x, float y, float z) {
        const int to = target(x, y, z);
        if (phase < to) {
            phase += 4 * frames;
            if (phase > to) phase = to;
        } else if (phase > to) {
            phase -= 2 * frames;
            if (phase < to) phase = to;
        }
        const float t = float(phase) / full;
        return int(peak * (t * t * (3.f - 2.f * t)) + 0.5f);
    }

    bool finished() const { return leaving && phase == 0; }
};
