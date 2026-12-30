// The game thread writes the GameCube command. The display thread polls it.
// Keep a revision so an off/on pair between two display ticks retriggers.
#pragma once
#include <atomic>
#include <cstdint>

class PadMotor {
    std::atomic<uint64_t> state{0};

public:
    uint64_t snapshot() const { return state.load(std::memory_order_relaxed); }
    uint32_t command() const { return uint32_t(snapshot()); }

    void set(uint32_t command) {
        auto old = snapshot();
        while (uint32_t(old) != command) {
            const uint64_t next = ((old >> 32) + 1) << 32 | command;
            if (state.compare_exchange_weak(old, next, std::memory_order_relaxed))
                break;
        }
    }
};
