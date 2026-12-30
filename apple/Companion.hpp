// Recovery for one stalled player/companion pair, in 60 Hz game ticks.
#pragma once
#include <cmath>
#include <cstring>
#include <initializer_list>

namespace companion {
struct XY {
    float x = 0, y = 0;
    XY operator+(XY b) const { return {x + b.x, y + b.y}; }
    XY operator-(XY b) const { return {x - b.x, y - b.y}; }
    XY operator*(float k) const { return {x * k, y * k}; }
    float dot(XY b) const { return x * b.x + y * b.y; }
    float squared() const { return dot(*this); }
};

// The two roaming scripts share the original idle / search states. Named
// actors, vehicles and every other order (including cover) keep their rules.
inline bool roaming(const char* name, int state) {
    return (state == 13 || state == 14 || state == 17) &&
           (!std::strcmp(name, "AlliedSoldier_A") || !std::strcmp(name, "AlliedBuddy"));
}

struct Recovery {
    XY playerStart, allyStart, axis, goal, landing;
    bool turning = false;
    float held = 0, remaining = 0;
    int attempts = 0;

    template<class Clear>
    bool plan(XY player, XY ally, Clear clear) {
        XY side{-axis.y, axis.x};
        float offset = (ally - player).dot(side);
        if (offset < 0) side = side * -1.f;
        // The ally's player-contact sphere and the player's capsule have
        // a combined radius of 1.40. Prefer moving farther to the same side.
        for (float width : {1.50f, 0.85f, 0.50f}) {
            for (float sign : {1.f, -1.f}) {
                const float travel = width - sign * std::fabs(offset);
                if (travel < .20f || travel > 1.65f) continue;
                const XY delta = side * (sign * travel) + axis * .20f;
                // Do not cut through the player to reach the opposite side.
                if (delta.dot(ally - player) < 0 || !clear(ally, ally + delta)) continue;
                goal = ally + delta;
                turning = false;
                remaining = 66;
                return true;
            }
            // Inside a narrow jamb there may be no lateral room until
            // the ally takes one pace out. Require space for BOTH legs.
            if (width == 1.50f) {
                const XY out = ally + axis * .65f;
                const XY across = out + side * (width - std::fabs(offset));
                if (clear(ally, out) && clear(out, across)) {
                    goal = out;
                    landing = across;
                    turning = true;
                    remaining = 88;
                    return true;
                }
            }
        }
        return false;
    }

    // Return a horizontal velocity for this simulation step only. The
    // caller rechecks eligibility and retains the game's collision solver.
    template<class Clear>
    XY update(float dt, XY player, XY ally, XY input, bool contact, Clear clear) {
        const XY gap = ally - player;
        const float power = input.squared();
        if (!(dt > 0 && dt <= 6 && power >= .09f && power <= 2.1f && gap.squared() < 2.65f * 2.65f)) {
            *this = {};
            return {};
        }
        const XY direction = input * (1.f / std::sqrt(power));
        if (remaining > 0) {
            if (axis.dot(direction) < .8f || gap.dot(axis) < -.10f) {
                *this = {};
                return {};
            }
        } else {
            if (!contact || gap.dot(direction) < .8f * std::sqrt(gap.squared())) {
                *this = {};
                return {};
            }
            if (!held || (player - playerStart).squared() > .12f * .12f ||
                (ally - allyStart).squared() > .12f * .12f || axis.dot(direction) < .9f) {
                playerStart = player;
                allyStart = ally;
                axis = direction;
                held = 0;
            }
            if (attempts >= 2 || (held += dt) < 75) return {};
            held = 0;
            ++attempts;
            if (!plan(player, ally, clear)) return {};
        }

        if (turning && (goal - ally).squared() <= .015f * .015f) {
            turning = false;
            goal = landing;
        }
        const XY delta = goal - ally;
        const float distance = std::sqrt(delta.squared());
        if (!(distance > .015f && distance <= 1.75f)) {
            remaining = 0;
            return {};
        }
        const float speed = distance < dt * .03f ? distance / dt : .03f;
        const XY velocity = delta * (speed / distance);
        if (!clear(ally, ally + velocity * dt)) {
            remaining = 0;
            return {};
        }
        remaining -= dt;
        return velocity;
    }
};
} // namespace companion
