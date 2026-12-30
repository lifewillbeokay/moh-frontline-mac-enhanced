// Game-independent geometry for the part of a shot between shooter and muzzle.
#pragma once
#include <cmath>

namespace cover {
inline bool eligible(bool enhanced, bool multiplayer, bool projectile, int roundId) {
    return enhanced && !multiplayer && projectile && roundId == 4;
}

// High-detail collision temporarily changes a soldier's ID from 2 to 13.
inline bool heldEnemy(int team, int ownerId, bool heldGun) {
    return team == 2 && (ownerId == 2 || ownerId == 13) && heldGun;
}

// The original group rejection test skips both segments when one ends and
// the next starts on a plane. The triangle test still decides actual contact.
inline bool visitPlane(float a, float b, bool enemyRound) {
    return a * b < 0.f || (enemyRound && ((a == 0.f) != (b == 0.f)));
}

inline int pairIndex(int id) {
    if (id < 0 || id >= 29)
        return -1;
    return id > 4 ? id * (id + 1) / 2 + 4 : 10 + id;
}

template <typename Point, typename Trace> bool retract(Point center, Point& tip, Trace trace) {
    const float dx = tip.x - center.x, dy = tip.y - center.y;
    const float length = std::sqrt(dx * dx + dy * dy);
    // A scripted remote emitter or a corrupt pose is not a held rifle.
    if (!(length > 0.f && length <= 2.f && std::abs(tip.z - center.z) <= 2.25f))
        return false;
    center.z = tip.z; // A raised barrel may legitimately clear a low parapet.
    const float t = trace(center, tip, length);
    if (!(t > 0.f && t <= 1.f))
        return false;
    // Back up two centimetres, slightly more than CONTACT_EPSILON.
    const float start = t * length > 0.02f ? t - 0.02f / length : 0.f;
    tip.x = center.x + dx * start;
    tip.y = center.y + dy * start;
    return true;
}
} // namespace cover
