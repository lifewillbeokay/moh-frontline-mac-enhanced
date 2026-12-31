// The first point of one train-yard patrol is behind a solid contact.
// Allow the ordinary spline entry test to succeed after a sustained stall.
#pragma once
#include "Companion.hpp"

namespace patrol {
using companion::XY;

// No actor pointer survives a despawn or crosses a save boundary. Only the
// single placed guard on this route can contribute samples.
struct Stall {
    unsigned lastFrame = 0;
    float since = 0;
    XY anchor{};

    bool ready(unsigned frame, float now, XY position, XY toStart, XY normal) {
        const float d2 = toStart.squared();
        const float into = -toStart.dot(normal);
        if (!(d2 >= .25f && d2 <= 1.f && into > 0 && into * into >= .9f * .9f * d2)) {
            *this = {};
            return false;
        }
        if (!lastFrame || frame != lastFrame + 1 || now < since ||
            (position - anchor).squared() > .10f * .10f) {
            anchor = position;
            since = now;
        }
        lastFrame = frame;
        if (now - since < 1.25f) return false;
        // A failed clearance test may retry only after another full wait.
        *this = {};
        return true;
    }
};

inline bool away(XY step, XY normal) {
    return step.dot(normal) > .25f && step.squared() <= 1.5f * 1.5f;
}
} // namespace patrol
