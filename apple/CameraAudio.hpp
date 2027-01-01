#pragma once

#include <cmath>
#include <cstdint>

namespace mixer {

// Game-side only. Positions, unlike scene pointers, survive asynchronous
// playback, destroyed actors and a restore into another process.
struct Origin {
    float x, y, z;
    int16_t elevation; // original height, or zero for a non-positional event
    bool blocked{};
};

struct Bearing {
    uint16_t angle;
    int16_t height;
};

struct Listener {
    float m[4][3];
    bool ready;

    void update(const float camera[4][4]) {
        ready = false;
        if (!camera) return;
        for (int i = 0; i < 4; ++i) {
            for (int j = 0; j < 3; ++j) {
                if (!std::isfinite(camera[i][j])) return;
                m[i][j] = camera[i][j];
            }
        }
        ready = true;
    }

    bool project(Origin point, Bearing& out) const {
        if (!ready || !point.elevation) return false;
        const float x = point.x - m[3][0], y = point.y - m[3][1], z = point.z - m[3][2];
        auto dot = [&](int i) { return x * m[i][0] + y * m[i][1] + z * m[i][2]; };
        const float right = dot(0), forward = dot(1), up = dot(2);
        const float flat = right * right + forward * forward;
        const float length = flat + up * up;
        if (!std::isfinite(length) || length < 0.0001f) return false;
        // Bank angles wrap once per 65536 units. The host takes hundredths of a degree.
        out.angle = flat < length * 1e-12f ? 0 :
            uint16_t(std::lround(std::atan2(right, forward) * 10430.37835f));
        out.height = int16_t(std::lround(std::atan2(up, std::sqrt(flat)) * 5729.57795f));
        return true;
    }
};

// Each module instance owns one slot, including while an event waits for
// a delayed start. The GameCube layouts have room for a 16-bit index only.
// Zero is reserved for local audio. On exhaustion retain the original pan.
struct WorldAudio {
    static constexpr unsigned capacity = 256, voiceCount = 61;
    struct Entry {
        Origin point;
        int event;
    } entries[capacity];
    struct Voice {
        Origin point;
        int handle;
    } voices[voiceCount]; // SNDDRV::voices
    Listener listener;

    const Origin* find(unsigned id, int event) const {
        if (!id || id > capacity) return nullptr;
        const auto& entry = entries[id - 1];
        return entry.point.elevation && entry.event == event ? &entry.point : nullptr;
    }

    void release(unsigned id, int event) {
        if (find(id, event)) entries[id - 1] = {};
    }

    uint16_t store(unsigned id, int event, Origin point) {
        if (!point.elevation) {
            release(id, event);
            return 0;
        }
        if (!find(id, event)) {
            for (id = 1; id <= capacity; ++id)
                if (!entries[id - 1].point.elevation) break;
            if (id > capacity) return 0;
        }
        entries[id - 1] = {point, event};
        return uint16_t(id);
    }
};

extern WorldAudio worldAudio;
} // namespace mixer
