#pragma once
#include "BotNavigation.hpp"

namespace duel {
// 7_1 has a single cylindrical ladder with three narrow exits. Positions
// are relative to its trigger. The top opening faces south, the others east.
// Probe the mesh before enabling each route. A wall or missing platform must
// never turn into a blind jump.
struct Tower {
    Point shaft;
    struct Stop {
        Point offset;
        float rise;
        Point lookout;
    };
    static constexpr Stop stops[] = {
        {{1.55f, 0}, 0, {}},
        {{1.30f, 0}, 5.51f, {.55f,-1.05f}},
        {{1.85f, 0}, 8.52f, {2.0f,-1.35f}},
        {{.40f,-.92f}, 12.52f, {1.95f,-.95f}}
    };
    Landing decks[3];
    float feet[4];
    int levels, scanned;

    Point entry(int level) const { return shaft + stops[level].offset; }
    Landing& deck(int level) { return decks[level - 1]; }

    template<class Sample>
    void start(Point ladder, const Streets& map, Sample sample) {
        shaft = ladder;
        int base = map.cell(entry(0));
        if (!map.open[base]) return;
        feet[0] = map.floor[base];
        for (int i = 1; i <= 3; ++i) {
            Point p = entry(i);
            if (!sample(p, feet[0] + stops[i].rise, feet[i])) break;
            deck(i).start(p, p, feet[i]);
            ++levels;
        }
    }
    template<class Sample>
    bool scan(Sample sample) {
        if (scanned < levels && deck(scanned + 1).scan(80, sample)) ++scanned;
        return scanned == levels;
    }
    int floorAt(Point pos, float z) const {
        if ((pos - shaft).length() < 7)
            for (int i = levels; i > 0; --i)
                if (fabsf(z - feet[i] - .4f) < 1.25f) return i;
        return 0;
    }
};

constexpr Tower::Stop Tower::stops[];

struct Climb {
    enum Phase { Walking, Mount, Riding, Exit };
    Phase phase;
    int level, to, lastSeen;
    float wait, elapsed, cooldown;
    bool ascending;

    void begin(int destination) {
        to = destination;
        ascending = to > level;
        phase = Mount;
        elapsed = 0;
    }

    // The player only moves vertically while holding forward on the
    // ladder. Pitch chooses the sign. Strafe crosses the trigger boundary.
    struct Controls {
        Point face;
        float pitch;
        int forward, strafe;
    };
    Controls step(const Tower& t, Point p, float z, float dt, bool attached, bool grounded) {
        elapsed += dt;
        if (phase == Mount && attached) phase = Riding;
        if (phase == Riding) {
            float end = t.feet[to] + (ascending ? .59f : .48f);
            if ((ascending ? z >= end : z <= end) || !attached) phase = Exit;
        }
        bool top = (phase == Mount ? level : to) == 3;
        Controls c{top ? Point{1,0} : Point{0,1}, ascending ? .48f : -.48f, 0, 0};
        if (phase == Mount) {
            Point d = t.entry(level) - p;
            float error = top ? d.x : d.y;
            if (fabsf(error) > .075f) c.forward = error > 0 ? 1 : -1;
            else c.strafe = -1;
        } else if (phase == Riding) {
            c.forward = 1;
        } else if (phase == Exit) {
            Point d = t.entry(to) - p;
            if (attached || (top ? -d.y : d.x) > .075f) c.strafe = 1;
            else if (grounded) {
                level = t.floorAt(p,z);
                phase = Walking;
                wait = 0;
                if (!level) cooldown = 7;
            }
        }
        // A blocked opening, missed mount or interrupted ride must not
        // leave movement latched. Re-evaluate from the actual landing.
        if (elapsed > 12 || (phase == Mount && elapsed > 2.5f)) {
            if (attached) {
                to = 0;
                ascending = false;
                phase = Riding;
            } else {
                level = t.floorAt(p,z);
                cooldown = 4;
                phase = Walking;
            }
            elapsed = 0;
        }
        return c;
    }
};
} // namespace duel
