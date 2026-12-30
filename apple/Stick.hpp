#pragma once
#include <atomic>
#include <cmath>

namespace stick {
enum Setting { Look, Aim, Scope, DeadZone, Invert, Rumble, Count };

inline int limit(int index, int value) {
    if (index == Rumble) return value <= 0 ? 0 : value >= 100 ? 100 : (value + 12) / 25 * 25;
    if (index == Invert) return value != 0;
    if (index == DeadZone) return value < 0 ? 0 : value > 40 ? 40 : value;
    return value < 25 ? 25 : value > 300 ? 300 : value;
}

// Percentages of the original rates. The dead zone starts after the
// game's own filtering. Remap its remaining radius to keep full deflection.
class Tuning {
    std::atomic<int> values[Count] = {{100}, {100}, {100}, {0}, {0}, {50}};
public:
    int get(int index) const {
        return index >= 0 && index < Count ? values[index].load(std::memory_order_relaxed) : 0;
    }
    void set(int index, int value) {
        if (index >= 0 && index < Count)
            values[index].store(limit(index, value), std::memory_order_relaxed);
    }

    void apply(bool zoom, bool scope, float x, float y, float& pitch, float& yaw) const {
        const int speed = get(zoom ? (scope ? Scope : Aim) : Look);
        const int zone = get(DeadZone);
        if (speed != 100 || zone) {
            float scale = speed * 0.01f;
            if (zone) {
                const float d = zone * 0.01f;
                const float r = std::sqrt(x * x + y * y) / 127.0f;
                if (r <= d) scale = 0;
                else if (r < 1) scale *= (r - d) / ((1 - d) * r);
            }
            pitch *= scale;
            yaw *= scale;
        }
        if (get(Invert)) pitch = -pitch;
    }
};
} // namespace stick
