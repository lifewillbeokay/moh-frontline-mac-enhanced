#pragma once

#include <algorithm>
#include <cmath>

namespace controls {
// Keep fast flicks inside a small margin of the frustum the game culled.
// Pitch here is positive down. The Metal camera's elevation is positive up.
template<class Turn>
bool turn(float gain, float pitch, float right, float up, Turn& result) {
    if (!(gain > 0) || !std::isfinite(gain) || !std::isfinite(pitch) ||
        !std::isfinite(right) || !std::isfinite(up) || std::abs(pitch) > 1.45f) return false;
    const float limit = 0.04f;
    result.yaw = std::min(limit, std::max(-limit, -gain * right));
    result.pitchMin = std::max(-limit, pitch - 1.45f);
    result.pitchMax = std::min(limit, pitch + 1.45f);
    result.pitch = std::min(result.pitchMax, std::max(result.pitchMin, gain * up));
    return result.yaw != 0 || result.pitch != 0;
}

// Let a held input release only a crouch it started. A blocked BeginStand
// leaves crouched set, so release is retried once there is headroom.
inline bool changeCrouch(bool& owned, bool hold, bool held, bool press, bool crouched, bool allowed) {
    if (!hold) {
        owned = false;
        return press && allowed;
    }
    if (!crouched) owned = false;
    if (!allowed) return false;
    if (held || press) owned = true;
    return crouched ? owned && !held : owned;
}
} // namespace controls
