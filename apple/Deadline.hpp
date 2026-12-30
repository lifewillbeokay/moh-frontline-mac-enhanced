#pragma once

#include <mach/mach_time.h>
#include <sys/event.h>
#include <unistd.h>

// One private timer per worker. Wait on the existing absolute Mach deadlines
// with minimal timer coalescing, without a spin loop or a dispatch queue hop.
class FrameDeadline {
    const int queue;

public:
    explicit FrameDeadline(bool precise) : queue(precise ? kqueue() : -1) {}
    FrameDeadline(const FrameDeadline&) = delete;
    FrameDeadline& operator=(const FrameDeadline&) = delete;

    ~FrameDeadline() {
        if (queue >= 0) close(queue);
    }

    void wait(uint64_t deadline) const {
        if (queue >= 0 && mach_absolute_time() < deadline) {
            struct kevent request{}, event{};
            EV_SET(&request, 1, EVFILT_TIMER, EV_ADD | EV_ONESHOT,
                   NOTE_MACHTIME | NOTE_ABSOLUTE | NOTE_CRITICAL, deadline, nullptr);
            if (kevent(queue, &request, 1, &event, 1, nullptr) == 1 &&
                !(event.flags & EV_ERROR) && mach_absolute_time() >= deadline)
                return;
        }
        // Keep the original wait for Classic, unavailable timers and signals.
        mach_wait_until(deadline);
    }
};
