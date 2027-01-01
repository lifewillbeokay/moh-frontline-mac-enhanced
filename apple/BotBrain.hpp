#pragma once
#include "BotSkill.hpp"

namespace duel {
inline float clampTurn(float angle, float limit) {
    return fmaxf(-limit, fminf(angle, limit));
}

// The normal multiplayer radar shows bearing, with range capped at 50.
// Refresh a coarse search point occasionally. No height or aim from radar.
inline Point radar(Point here, Point delta) {
    float length = delta.length();
    if (length > 50) delta = delta * (50 / length);
    Point p = here + delta;
    return {roundf(p.x / 2) * 2, roundf(p.y / 2) * 2};
}

// Only a clear sighting can authorize a shot. Favor a target already in
// the sights, but switch if a much closer opponent crosses the firing lane.
struct Opponents {
    int current;
    int sight = -1, blip = -1;
    float sightCost = 0, blipCost = 0;
    bool retained = false;

    void consider(int slot, float distance, float angle, bool visible, bool sampleRadar) {
        if (slot == current) retained = true;
        if (visible) {
            float cost = (distance + 4 * fabsf(angle)) * (slot == current ? .70f : 1.f);
            if (sight < 0 || cost < sightCost) {
                sight = slot;
                sightCost = cost;
            }
        } else if (sampleRadar) {
            float cost = fminf(50, distance) * (slot == current ? .85f : 1.f);
            if (blip < 0 || cost < blipCost) {
                blip = slot;
                blipCost = cost;
            }
        }
    }
    int pick(bool remembering) const {
        if (sight >= 0) return sight;
        if (retained && (remembering || blip < 0)) return current;
        return blip;
    }
};

struct Cover {
    enum Phase { Exposed, Retreat, Hold, Peek };
    Phase phase;
    Point hide, edge;
    float elapsed, cooldown;
    int health;

    // Search outward from the last firing lane. Both the head and torso
    // must be hidden, with a short, walkable return to a clear shot.
    template<class Map, class Blocked>
    bool find(const Map& map, Point pos, Point threat, Blocked blocked) {
        Point d = threat - pos;
        if (d.length() < 4) return false;
        d = d * (1 / d.length());
        Point right{d.y, -d.x};
        float best = 5;
        for (float back : {0.f, .65f, -.5f, 1.f}) {
            for (int side : {-1, 1}) {
                Point dir = right * (side * sqrtf(1 - back * back)) - d * back;
                Point lane = pos;
                for (float dist : {.7f, 1.45f, 2.2f, 3.f, 3.8f}) {
                    float cost = dist + fabsf(back) * .5f;
                    if (cost >= best) break;
                    Point p = pos + dir * dist;
                    if (!map.walkable(pos, p)) break;
                    if (!blocked(p, false)) {
                        lane = p;
                        continue;
                    }
                    if (!blocked(p, true)) continue;
                    // Don't balance on the very edge of the occluder.
                    if (!blocked(p - dir * .2f, false)) continue;
                    hide = p;
                    edge = lane;
                    best = cost;
                    break;
                }
                if (back == 1) break;
            }
        }
        if (best == 5) return false;
        phase = Retreat;
        elapsed = 0;
        return true;
    }

    void finish() {
        phase = Exposed;
        cooldown = 3;
    }

    void update(float dt, Point pos, bool visible, bool reload, float pause) {
        elapsed += dt;
        cooldown -= dt;
        if (phase == Retreat) {
            if ((hide - pos).length() < .16f) {
                phase = Hold;
                elapsed = 0;
            } else if (elapsed > 1.2f) finish();
        } else if (phase == Hold) {
            if (visible) finish(); // Flanked, or the cover was destroyed.
            else if ((!reload && elapsed > pause) || elapsed > 4) {
                phase = Peek;
                elapsed = 0;
            }
        } else if (phase == Peek && (visible || (edge - pos).length() < .16f || elapsed > 1)) {
            finish();
        }
    }
};

struct Brain {
    Cover cover;
    Skill skill = difficulty(1);
    Decisions decisions;
    static constexpr float turnSpeed = 3.6f;
    float preferredRange = 17;
    float contact, clock, sampleIn, memory, reloadIn, checkIn, escape;
    Point target, previous, aim, lastShooter, lastEnemy;
    float aimZ, stepLeft, stepCooldown, searching;
    float still, burstLeft;
    int patrol, retries, stepSide, searchIndex;
    bool tracking, firing, fired;
    float throwFrames, throwTimeout, throwWait;

    // The player script begins counting only after the wind-up animation.
    // Keep the trigger down until the game's own hold counter reaches the
    // desired strength. Leave time for the release animation before retrying.
    bool throwGrenade(float dt, float held, float range, bool start) {
        throwWait -= dt;
        if (throwFrames <= 0 && throwWait <= 0 && start && range >= 5 && range <= 21) {
            throwFrames = 14 + 3.2f * range;
            throwTimeout = 2.5f;
        }
        if (throwFrames <= 0) return false;
        throwTimeout -= dt;
        if (held < throwFrames && throwTimeout > 0) return true;
        throwFrames = 0;
        throwWait = 1.4f;
        return false;
    }

    void loseSight() {
        contact = burstLeft = still = 0;
        fired = firing = false;
    }

    // BotFireCurrentWeapon leads by one frame plus flight time. Use only
    // consecutive visible samples. Normalize motion to one 60 Hz frame.
    void observe(float dt, Point pos, Point spot, float height, float speed) {
        Point delta = spot - pos;
        float range = fmaxf(.1f, delta.length());
        float scale = contact > 0 && dt > 0 ? 1 / (dt * 60) : 0;
        Point motion = (spot - lastEnemy) * scale;
        float own = (pos - lastShooter).length() * scale;
        lastShooter = pos;
        lastEnemy = spot;
        float travel = motion.length();
        still = travel > .01f || own > .01f ? 0 : still + dt;
        float offset = skill.offset(contact) * (1 + 10 * travel) * (1 + 10 * fminf(1, own));
        if (still > 4 * (1 + skill.accuracy) && range < 25) offset *= .25f;
        // Frontline turns the whole player to aim. Scale the curve inside
        // ten metres so close fights keep their skill differences instead
        // of pinning every aim point at the edge of the turn limit.
        offset *= fminf(1, range * .1f);
        Point side{-delta.y / range, delta.x / range};
        float lead = speed > 0 ? 1 + range / speed : 0;
        aim = spot + motion * lead + side * clampTurn(offset, range * .5f);
        aimZ = height;
    }

    bool inBurst() const { return firing; }

    // Close long gaps between bursts. Don't rush into a wall, or advance
    // during a reload. Floor checks include the next few movement updates.
    template<class Map>
    bool approach(const Map& map, Point pos, Point forward, float range, float yaw) const {
        return contact > .16f && range > preferredRange && fabsf(yaw) < .25f &&
               !inBurst() && map.walkable(pos, pos + forward * 1.1f);
    }

    // StrafeEnemy picks movement and rest intervals independently of
    // shooting. Recheck the floor throughout the move, including at ledges.
    template<class Clear>
    int sidestep(float dt, bool visible, float yaw, bool reloading, Clear clear) {
        if (!visible || fabsf(yaw) > .55f) {
            stepLeft = stepCooldown = 0;
            return 0;
        }
        stepCooldown -= dt;
        if (stepLeft > 0 && !clear(stepSide, 1.1f)) stepLeft = 0;
        if (stepLeft <= 0) {
            if (contact < .16f || (stepCooldown > 0 && !reloading)) return 0;
            stepCooldown = .28f; // Recheck a blocked position at most four times a second.
            if (!reloading && !skill.strafe(decisions.roll(), preferredRange)) return 0;
            int side = decisions.roll() < .5f ? -1 : 1;
            if (!clear(side, 1.1f)) {
                side = -side;
                if (!clear(side, 1.1f)) return 0;
            }
            stepSide = side;
            stepLeft = skill.moveTime(decisions.roll());
            stepCooldown = stepLeft + skill.restTime(decisions.roll());
        }
        stepLeft -= dt;
        return stepSide;
    }

    // Back up and sidestep before retrying a blocked turn. Avoid the
    // next cell only when the alternate route still reaches this one.
    template<class Map>
    int recover(Map& map, Point here, float dt, bool moving) {
        if (escape > 0) {
            escape -= dt;
            return retries % 2 ? 1 : -1;
        }
        if (!moving) {
            checkIn = 0;
            return 0;
        }
        if (checkIn <= 0) previous = here;
        checkIn += dt;
        if (checkIn < .7f) return 0;
        checkIn = 0;
        if ((here - previous).length() > .55f) return 0;
        ++retries;
        escape = .28f;
        int i = map.nearest(here);
        map.route(target, map.next[i]);
        if (!map.next[i]) map.route(target);
        return 0;
    }

    bool fire(float dt, bool visible, float right, float up, float range, float refire) {
        if (!visible) {
            loseSight();
            return false;
        }
        if (!contact) burstLeft = skill.duration(false, decisions.roll(), refire);
        contact += dt;
        burstLeft -= dt;
        if (burstLeft <= 0) {
            firing = !firing;
            burstLeft += skill.duration(firing, decisions.roll(), refire);
        }
        if (!firing || fabsf(right) > .024f + .12f / range ||
            fabsf(up) > .03f + .17f / range) return false;
        fired = true;
        return true;
    }

    template<class Map>
    void seek(Map& map, Point here, const Point* starts, int count, float dt,
              bool visible, bool radarOn, Point other) {
        sampleIn -= dt;
        memory -= dt;
        if (visible) {
            target = other;
            memory = 2.5f;
            sampleIn = 0;
            searching = 0;
            tracking = true;
            return;
        }
        if (contact > 0) {
            // A failed direct chase goes back to the normal radar search.
            float chance = decisions.roll(), limit = decisions.roll();
            if (!skill.chase(chance, limit, (target - here).length())) memory = 0;
            map.route(target);
        }
        bool arrived = map.arrived(here);
        if (memory > 0 && !arrived) return;
        if (radarOn && sampleIn <= 0) {
            target = radar(here, other - here);
            sampleIn = 1.4f;
            tracking = true;
            map.route(target);
            // A rounded radar dot can land against the wrong side of a
            // corner. After scanning there, try a nearby approach.
            if (map.arrived(here) && searching > .75f) {
                const Point offsets[] = {{3,0}, {0,3}, {-3,0}, {0,-3}};
                for (int i = 0; i < 4; ++i) {
                    Point p = target + offsets[searchIndex++ % 4];
                    if (!map.contains(p)) continue;
                    target = p;
                    map.route(target);
                    break;
                }
                searching = 0;
            }
        } else if (count && (!map.goal || (arrived && !radarOn) || (tracking && !radarOn))) {
            target = starts[patrol++ % count];
            tracking = false;
            map.route(target);
        }
        searching = radarOn && map.arrived(here) ? searching + dt : 0;
    }
};
} // namespace duel
