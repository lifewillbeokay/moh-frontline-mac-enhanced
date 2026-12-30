#pragma once

// The window system can schedule presentation several refreshes ahead
// of the callback. Estimate that lead once. Recalibrate after a mode change
// or a delayed callback, without following sub-millisecond wake-up jitter.
class DisplayPhase {
    double lead = -1;
    double previous = -1;

public:
    double cutoff(double target, double now) {
        const double sample = target > now ? target - now : 0;
        const bool reset = sample > lead + 0.003 || sample < lead - 0.003;
        if (reset) lead = sample;
        // Allow a queued texture near the VI boundary to cover the time
        // between a retrace coming due and its interrupt being serviced.
        double next = target - lead + 0.002;

        // A small forward correction to the display target just after a
        // repeat can otherwise skip a frame and repeat again. Limit only
        // sub-millisecond overshoot. A missed refresh or mode change must
        // resynchronize immediately, without building up a backlog.
        constexpr double tick = 1001.0 / 60000.0;
        const double limit = previous + tick;
        if (!reset && next > limit && next - limit < 0.0005)
            next = limit;
        previous = next;
        return next;
    }

    template <typename Frame>
    static bool queued(const Frame& frame, double cutoff) {
        return !frame.black && frame.xfb && !frame.nextBlack && frame.nextXfb &&
               frame.nextXfb != frame.xfb && frame.nextLatchTime <= cutoff;
    }
};
