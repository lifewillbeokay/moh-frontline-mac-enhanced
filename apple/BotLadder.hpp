#pragma once
#include "BotNavigation.hpp"

namespace duel {
// A ladder trigger describes a vertical cylinder. It doesn't identify the
// open side, the handrail, or the narrow lane clear of collision geometry.
// Offsets are relative to the cylinder, in placed ladder order on the US
// disc. The two landings still require actual floor and headroom checks.
struct Ladder {
    struct Approach {
        Point bottom, top, lane;
        float jump = 0; // Distance from lane at which to clear a lip on descent.
    };
    static Approach approach(int stage, int id) {
        switch (stage) {
        case 2: // Port Authority. The four crane landings have raised sills.
            if (id >= 1 && id <= 4) {
                float side = id == 1 || id == 4 ? -1.f : 1.f;
                return {{0,side*1.45f}, {0,-side*1.5f}, {0,side*.46f}, 2.f};
            }
            switch (id) {
            case 5: return {{0,-1.45f}, {0,1.4f}, {0,-.5f}};
            case 6: return {{-1.3f,.25f}, {1.3f,.25f}, {-.43f,.19f}};
            case 7: return {{1.35f,.25f}, {-1.35f,.25f}, {.36f,.22f}};
            case 8: return {{1.3f,.25f}, {-1.3f,.25f}, {.44f,.12f}};
            case 9: return {{1.45f,0}, {-1.85f,0}, {.7f,0}, 2.82f};
            case 10: return {{-1.55f,0}, {1.5f,0}, {-.7f,0}};
            case 11: return {{1.35f,0}, {-1.35f,0}, {.4f,0}};
            }
            break;
        case 3: // Cleaning House. Two ladders exit at right angles.
            if (id == 1 || id == 3) return {{-1.65f,0}, {0,id == 1 ? -1.45f : 1.45f}, {-.55f,0}};
            if (id == 2) return {{1.95f,0}, {-1.65f,0}, {.8f,0}};
            break;
        case 6: // The Hawks Nest
            if (id == 1) return {{0,1.4f}, {0,-1.3f}, {0,.48f}};
            if (id == 2) return {{-1.4f,0}, {.9f,0}, {-.46f,0}};
            break;
        case 7: // Trial by Fire
            if (id == 1) return {{-1.35f,0}, {1.35f,0}, {-.4f,0}};
            if (id == 2) return {{-1.35f,.2f}, {1.35f,.2f}, {-.05f,.2f}};
            break;
        case 8: // Miner 1945-er
            if (id == 1) return {{-1.45f,0}, {1.45f,0}, {-.58f,0}};
            if (id == 2) return {{0,1.5f}, {0,-1.45f}, {0,.5f}};
            if (id == 3) return {{-1.65f,.35f}, {1.4f,.35f}, {-.65f,.35f}, 2.f};
            break;
        }
        return {};
    }

    Point center, lane, entry[2];
    float radius, low, high, floor[2], jump;
    uint16_t node[2];

    template<class Sample>
    bool setup(int stage, int id, Point origin, float z, const int16_t shape[4], Sample sample) {
        auto a = approach(stage, id);
        if (a.bottom.length() == 0 || shape[0] != 1) return false;
        center = origin;
        low = z + shape[3] / 16.f;
        high = z + shape[2] / 16.f;
        radius = shape[1] / 16.f;
        lane = origin + a.lane;
        jump = a.jump;
        entry[0] = origin + a.bottom;
        entry[1] = origin + a.top;
        if (radius < a.lane.length() || high <= low) return false;
        // Some roof surfaces start more than a metre below the top.
        return sample(entry[0], low + .4f, floor[0]) &&
               (sample(entry[1], high - .45f, floor[1]) ||
                sample(entry[1], high - 1.1f, floor[1])) && floor[1] > floor[0] + 2;
    }

    bool near(Point p, float z) const {
        return (p - center).length() < radius + .25f && z >= low - .25f && z <= high + .25f;
    }
};

// Climbing changes the meaning of forward to vertical motion. Approach
// sideways so the same strafe can continue into the cylinder. Only the
// player physics and trigger code decide when we attach and detach.
struct Ride {
    enum Phase { Idle, Mount, Travel, Leave };
    Phase phase;
    int ladder, to;
    float elapsed, aligned, stalled, lastZ;
    bool failed, jumped;

    void start(int id, int destination, float z) {
        *this = {};
        ladder = id;
        to = destination;
        phase = Mount;
        lastZ = z;
    }
    Point outward(const Ladder& l) const {
        Point d = l.entry[phase == Leave ? to : 1-to] - l.lane;
        return d * (1 / d.length());
    }
    Point face(const Ladder& l) const {
        Point d = outward(l);
        return {-d.y,d.x};
    }
    struct Move {
        int forward = 0, strafe = 0;
        bool jump = false;
    };
    Move step(const Ladder& l, Point p, float z, float dt, bool facing, bool attached, bool grounded) {
        Move move;
        elapsed += dt;
        if (phase == Idle) return move;
        // A missed mount or a fall must not turn into a long walk off
        // the platform. When blocked on the ladder, return to the entry.
        if (phase == Travel && fabsf(z - lastZ) >= .16f) {
            stalled = 0;
            lastZ = z;
        }
        if (phase == Travel) stalled += dt;
        if ((phase == Mount && (elapsed > 3 || (z < l.floor[1-to] - .7f && !attached))) ||
            (phase == Leave && elapsed > 2.7f) || stalled > 1.2f || elapsed > 14) {
            if (!attached) {
                failed = true;
                phase = Idle;
                return move;
            }
            to = 1-to;
            phase = failed ? Leave : Travel;
            failed = true;
            stalled = elapsed = 0;
            return move;
        }
        if (!facing) return move;
        Point axis = outward(l), tangent = face(l), delta = p - l.lane;
        float across = delta.x * axis.x + delta.y * axis.y;
        float error = delta.x * tangent.x + delta.y * tangent.y;
        if (phase == Mount) {
            if (attached) {
                aligned += dt;
                // A further strafe near the far wall can carry us out of
                // the cylinder before the first vertical step.
                Point next = p - axis * .11f;
                if (across > .056f && aligned < .26f && (next - l.center).length() < l.radius)
                    move.strafe = -1;
                else {
                    phase = Travel;
                    lastZ = z;
                    elapsed = 0;
                }
            } else if (!to && !grounded && across < .2f) {
                // Brake in the air to catch the trigger below the lip.
                if (across < .11f) move.strafe = 1;
            } else if (fabsf(error) > .068f) {
                move.forward = error > 0 ? -1 : 1;
            } else {
                if (!to && grounded && !jumped && l.jump > 0 && across < l.jump) {
                    move.jump = jumped = true;
                }
                move.strafe = -1;
            }
        } else if (phase == Travel) {
            if (!attached || (to ? z >= l.high - .055f : z <= l.floor[0] + .56f)) {
                if (!attached && fabsf(z - l.floor[to] - .4f) > 1.5f) failed = true;
                phase = Leave;
                stalled = elapsed = 0;
            } else move.forward = 1;
        } else if (phase == Leave) {
            if (attached || across < (l.entry[to] - l.lane).length() - .08f) move.strafe = 1;
            else if (grounded) {
                failed |= fabsf(z - .4f - l.floor[to]) > .9f;
                phase = Idle;
            }
        }
        return move;
    }
};
} // namespace duel
