// A blocked approach to the start of a patrol can outlive the path search.
#pragma once
#include "Companion.hpp"

namespace patrol {
using companion::XY;

// Script IDs identify the lifetime of an actor. Keep no pointers to scene
// objects in the table. Inactive entries expire after one missed AI frame.
struct Stalls {
    struct Entry {
        unsigned lastFrame;
        int actor;
        unsigned path, order;
        float since, height;
        XY anchor, normal;
    };
    Entry entries[32]{};

    bool ready(int actor, unsigned path, unsigned order, unsigned frame, float now,
               XY position, float height, XY toStart, XY normal) {
        const float d2 = toStart.squared();
        const float into = -toStart.dot(normal);
        if (!(d2 >= .25f && d2 <= 1.f && into > 0 && into * into >= .9f * .9f * d2))
            return false;

        Entry* free = nullptr;
        for (auto& e : entries) {
            if (!e.lastFrame || frame - e.lastFrame > 1) {
                if (!free) free = &e;
                continue;
            }
            if (e.actor != actor) continue;
            if (e.lastFrame == frame) return false;
            if (e.path != path || e.order != order || now < e.since ||
                e.normal.dot(normal) < .90f || std::fabs(height - e.height) > .10f ||
                (position - e.anchor).squared() > .10f * .10f) {
                free = &e;
                break;
            }
            e.lastFrame = frame;
            if (now - e.since < 1.25f) return false;
            // Even a rejected preview has to wait another full interval.
            e = {};
            return true;
        }
        // Saturation leaves every existing patrol and the new actor alone.
        if (free) *free = {frame, actor, path, order, now, height, position, normal};
        return false;
    }
};

inline bool away(XY step, XY normal) {
    return step.dot(normal) > .25f && step.squared() <= 1.5f * 1.5f;
}
} // namespace patrol
