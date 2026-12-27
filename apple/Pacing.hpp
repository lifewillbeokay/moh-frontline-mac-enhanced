#pragma once

// The display link supplies a stable target time, usually one refresh ahead
// of its callback. Estimate that lead once. Recalibrate after a mode change
// or a delayed callback, without following sub-millisecond wake-up jitter.
class DisplayPhase {
    double lead = -1;

public:
    double cutoff(double target, double now) {
        const double sample = target > now ? target - now : 0;
        if (sample > lead + 0.003 || sample < lead - 0.003)
            lead = sample;
        // Allow a queued texture near the VI boundary to cover the time
        // between a retrace coming due and its interrupt being serviced.
        return target - lead + 0.002;
    }

    template <typename Frame>
    static bool queued(const Frame& frame, double cutoff) {
        return !frame.black && frame.xfb && !frame.nextBlack && frame.nextXfb &&
               frame.nextXfb != frame.xfb && frame.nextLatchTime <= cutoff;
    }
};
