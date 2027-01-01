#pragma once

#include <cmath>
#include <cstdint>

struct BSObject;

// Fire can outlive a trigger. Other loops fade inside it so that script
// handles, callbacks and scheduler slots keep their original lifetimes.
struct LoopFade {
    static constexpr int full = 48;
    int peak = 0;
    int ownerID = -1;
    float radius = 0, top = 0, bottom = 0;
    int phase = 0;
    bool leaving = false;

    enum class Region : uint8_t { None, Cylinder, Box };
    Region region = Region::None;
    uint16_t boxIndex = 0; // retained only for the orientation

    bool ambient() const { return region != Region::None; }
    bool isFire() const { return peak && !ambient(); }
    static LoopFade select(const BSObject* owner, int bank, int flags, int volume);
    void mixAmbient(int* event, float x, float y, float z, float scale) const;

    // Trigger lists start with a count. Some levels send other messages
    // alongside the stop event. Leave the whole list to the script VM.
    static bool contains(const uint32_t* messages, uint32_t id) {
        if (!messages) return false;
        for (uint32_t i = 0; i < messages[0]; ++i)
            if (messages[i + 1] == id) return true;
        return false;
    }

    // The fire bank is already silent near 89 scaled distance units.
    // If it would cut out before the end of the release, soften only
    // the far part of the curve. The envelope still reaches zero.
    static constexpr float carry = 3.f;
    static float soften(float scaled, float extent) {
        constexpr float near = 50.f, limit = 85.f;
        if (extent <= limit || scaled <= near) return scaled;
        const float excess = scaled - near;
        return near + excess / (1.f + excess / (limit - near));
    }

    float mixerDistance(float distance, float scale) const {
        return soften(distance * scale, radius > 0 ? (radius + carry) * scale : 0.f);
    }

    // Distance to a face in fade widths. Use half of a short axis at
    // most so the centre of even a small region keeps its original gain.
    static float margin(float distance, float extent) {
        return (extent - distance) / std::fmin(carry, extent * .5f);
    }

    static float smooth(float t) {
        if (t <= 0.f) return 0.f;
        if (t >= 1.f) return 1.f;
        return t * t * (3.f - 2.f * t);
    }

    float vertical(float z) const {
        return margin(std::fabs(z), z > 0 ? top : -bottom);
    }

    float cylinder(float x, float y, float z) const {
        return smooth(std::fmin(margin(std::sqrt(x*x + y*y), radius), vertical(z)));
    }

    float box(float x, float y, float z) const {
        // Match IsPointInTrigger's asymmetric vertical interval.
        const float side = std::fmin(margin(std::fabs(x), radius), margin(std::fabs(y), top));
        return smooth(std::fmin(side, vertical(z)));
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
        return int(peak * smooth(float(phase) / full) + 0.5f);
    }

    bool finished() const { return leaving && phase == 0; }
};
static_assert(sizeof(LoopFade) == 28);
