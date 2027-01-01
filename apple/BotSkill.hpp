#pragma once
#include "BotNavigation.hpp"

namespace duel {
// GR8E69 CreateBot uses a character record, never the campaign difficulty.
// Medians by portrait star count (7, 8, 8, 7 characters). Use only the
// traits with counterparts in Frontline free-for-all. See docs/Validation.md.
struct Skill {
    float accuracy, pursuit, resolve, camping, burst, mobility;

    float retreatHealth() const { return .65f * (1 - resolve); }
    bool chase(float roll, float limit, float distance) const {
        return roll * 256 < pursuit * 192 + 16 && distance < limit * (32 + 64 * pursuit);
    }
    bool strafe(float roll, float idealRange) const {
        return idealRange < roll * (30 - 20 * camping);
    }
    float moveTime(float roll) const { return .1f + roll * (.9f + 4 * mobility); }
    float restTime(float roll) const {
        float shortest = 10 * (1 - mobility) * (1 - mobility);
        return shortest + roll * (1 + 25 * mobility - shortest);
    }

    // ShootEnemy schedules a fresh interval at every trigger transition.
    // The pause includes the weapon's own refire time in sixtieths.
    float duration(bool firing, float roll, float refire) const {
        return firing ? 1.5f * burst * (.33f + .67f * roll)
                      : 3 * (1 - burst) * (.5f + .5f * roll) + refire / 60;
    }

    // UpdateTargetting samples a piecewise linear response every .2 s.
    // After the first four seconds only the last two seconds repeat.
    float offset(float elapsed) const {
        constexpr float response[] = {
            1, .906f, .772f, .480f, .171f, -.184f, -.394f, -.5f, -.353f, -.2f,
            0, .119f, 0, -.1f, 0, .084f, 0, -.1f, 0, .072f, -.044f
        };
        if (elapsed > 4) elapsed -= 2 * ceilf((elapsed - 4) * .5f);
        float x = fmaxf(0, elapsed) * fmaxf(.75f, accuracy) * 5;
        int i = int(x);
        float y = i >= 20 ? response[20] : response[i] + (x - i) * (response[i + 1] - response[i]);
        return y * (1 - accuracy) * 10;
    }
};

inline Skill difficulty(int level) {
    switch (level) {
    case 0: return {.1f, .3f, .4f, .20f, .30f, .20f};
    case 2: return {.7f, .7f, .8f, .35f, .75f, .55f};
    case 3: return {.8f, 1.f, 1.f, 0.f, .90f, 1.f};
    default: return {.5f, .6f, .5f, .40f, .70f, .60f};
    }
}

// GetIdealRange evaluates each weapon's range graph at its midpoint.
inline float idealRange(int weapon) {
    switch (weapon) {
    case 29: return 7;                          // Shotgun
    case 14: return 45;                         // Garand
    case 15: case 16: return 60;                // Springfield and Gewehr 43
    default: return 17;                         // SMGs, pistols, launchers
    }
}

// A separate stream per bot keeps combat decisions out of the game's RNG.
struct Decisions {
    uint32_t state = 1;
    float roll() {
        state = 1664525u * state + 1013904223u;
        return float(state >> 8) / 16777216.f;
    }
};
} // namespace duel
