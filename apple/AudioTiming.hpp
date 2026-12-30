#pragma once

#include <cstdint>

namespace mixer {

// The OS delivers interrupts serially, but several can run before the sound
// worker gets a turn. Give each 5 ms tick its own completed software mix.
// Only the emulated CPU touches this state, never the timer or device thread.
class MixQueue {
    uint32_t pending = 0;
    bool busy = false;

public:
    bool begin(bool clockTick) {
        if (clockTick) ++pending;
        if (busy || !pending) return false;
        busy = true;
        --pending;
        return true;
    }

    // After the worker has mixed, just before it sleeps. If another timer
    // tick beats the retry to the queue, the retry cannot add a new tick.
    bool finish() {
        busy = false;
        return pending != 0;
    }
};

// Owned entirely by the render callback. If the next pull would leave
// less than 2 ms in reserve, finish with a ramp to zero. Require a fresh
// reserve before resuming, even on exact multiples of the callback size.
class OutputRamp {
    static constexpr uint32_t fade = 64;     // 2 ms at 32 kHz
    static constexpr uint32_t refill = 320;  // 10 ms beyond one pull
    uint32_t level = fade;
    bool draining = false;

public:
    uint32_t prime(uint32_t startup, uint32_t frames, uint32_t capacity) const {
        if (frames >= capacity - refill) return capacity;
        const uint32_t need = frames + refill;
        return level && startup > need ? startup : need;
    }

    uint32_t begin(uint32_t queued, uint32_t frames, uint32_t threshold) {
        if (level == 0) {
            if (queued < threshold) return 0;
            draining = false;
        }
        const uint32_t take = queued < frames ? queued : frames;
        if (queued - take < fade) draining = true;
        return take;
    }

    float gain(uint32_t leftInPull) {
        if (draining) {
            if (level > leftInPull) --level;
        } else if (level < fade) {
            ++level;
        }
        return float(level) / fade;
    }
};

} // namespace mixer
