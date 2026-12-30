// Private platform interface. The simulation owns every capture and restore.
// Based on Frontline Rewritten 07f2da25, adapted to the 2.0 scheduler and mixer.
#pragma once
#include <cstddef>
namespace frontline::os {
struct StatePart {
    size_t bytes;
    void (*save)(void*);
    void (*load)(const void*);
};
struct Waiters {
    static constexpr int limit = 12;
    OSThread* threads[limit]{};
    OSThreadQueue* queues[limit]{};
    int count = 0;
    bool matches(const Waiters& other) const {
        if (count != other.count) return false;
        for (int i = 0; i < count; ++i)
            if (threads[i] != other.threads[i] || queues[i] != other.queues[i]) return false;
        return true;
    }
};
uint8_t* StateStackLimit();
bool StateWaiters(Waiters&);
bool StateDiscIdle();
StatePart StateHeaps();
StatePart StateClock();
StatePart StateSound();
OSTime StateWallTime();
void StateWakeClock();
void StateClearInput();
void StateResetSlots();
void StateFlushOutput();
}
// Metal resources and pose records live on the host. Slots own independent
// records, and retain the underlying immutable buffers.
extern "C" bool FEStateBodies(int slot, bool load);
extern "C" void FEStateDropBodies();
