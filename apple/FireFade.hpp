#pragma once

#include <cmath>
#include <cstdint>

// One envelope per scheduled fire. The game still owns the trigger, sound
// selection, normal distance loss and pan. Nothing here calls the script VM.
struct FireFade {
    static constexpr int full = 48;
    int peak = 0;
    int ownerID = -1;
    float radius = 0, top = 0, bottom = 0;
    int phase = 0;
    bool leaving = false;

    // Trigger lists start with a count. Some levels send other messages
    // alongside the stop event. Leave the whole list to the script VM.
    static bool stopsOnExit(const uint32_t* messages) {
        if (!messages) return false;
        for (uint32_t i = 0; i < messages[0]; ++i)
            if (messages[i + 1] == 67) return true;
        return false;
    }

    // The fire bank is already silent near 89 scaled distance units.
    // If it would cut out before the end of the release, soften only
    // the far part of the curve. The envelope still reaches zero.
    static constexpr float carry = 3.f;
    float mixerDistance(float distance, float scale) const {
        constexpr float near = 50.f, limit = 85.f;
        const float scaled = distance * scale;
        if (radius <= 0 || (radius + carry) * scale <= limit || scaled <= near) return scaled;
        const float excess = scaled - near;
        return near + excess / (1.f + excess / (limit - near));
    }

    // A lit fire can carry three more world units beyond a proximity exit.
    // An explicit stop inside the cylinder (or a different kind of trigger)
    // gets a short time fade only. Do not hold a loop across floors.
    int target(float x, float y, float z) const {
        if (!leaving) return full;
        if (radius <= 0 || z > top || z < bottom) return 0;
        const float gap = std::sqrt(x * x + y * y) - radius;
        if (gap < 0 || gap >= carry) return 0;
        return full - int(gap * (full / carry) + 0.5f);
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
