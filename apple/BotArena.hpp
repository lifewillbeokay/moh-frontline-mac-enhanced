#pragma once
#include "BotLadder.hpp"

namespace duel {
// More than one walkable surface can share the same radar coordinate.
// Flood from every spawn and connect neighboring floors within one step.
// All bots share these links, but each keeps its own routes.
struct Arena {
    static constexpr int width = 320, limit = 65535;
    // The station stairs rise almost half a unit per half-unit sample.
    static constexpr float step = .55f;
    using Index = uint16_t;
    struct Node {
        int cell;
        float z;
        Index layer, group, links[4];
    };
    Point origin;
    Index heads[width * width];
    Index exits[limit + 1];
    Index passage[limit + 1];
    static constexpr int maxLadders = 12;
    Ladder ladders[maxLadders];
    int ladderCount;
    uint8_t shaft[limit + 1]; // One-based. Zero keeps this a walking node.
    Node nodes[limit + 1];
    int count, scanned;

    int cell(Point p) const {
        p = (p - origin) * 2;
        if (!(p.x >= 1 && p.x < width - 1.5f && p.y >= 1 && p.y < width - 1.5f)) return 0;
        return int(p.x + .5f) + width * int(p.y + .5f);
    }
    Point center(int c) const {
        return origin + Point{float(c % width), float(c / width)} * .5f;
    }
    Index at(int c, float z, float tolerance) const {
        for (Index i = heads[c]; i; i = nodes[i].layer)
            if (fabsf(nodes[i].z - z) <= tolerance) return i;
        return 0;
    }
    Index add(int c, float z) {
        if (!c || count == limit) return 0;
        Index i = ++count;
        nodes[i] = {c, z, heads[c], i, {}};
        return heads[c] = i;
    }
    Index group(Index i) const {
        while (nodes[i].group != i) i = nodes[i].group;
        return i;
    }
    template<class Sample>
    void seed(Point pos, float z, Sample sample) {
        int c = cell(pos);
        if (!c) return;
        // Spawn triggers float above the floor. Verify support and clearance.
        float floor;
        for (float drop = .2f; drop < 4; drop += .5f) {
            if (!sample(center(c), z - drop, floor)) continue;
            if (!at(c, floor, step)) add(c, floor);
            return;
        }
    }
    // Start a flood on both landings. A rooftop may have no player
    // spawn, and narrow platforms can fall between half-metre samples.
    template<class Sample>
    void addLadder(Ladder ladder, Sample sample) {
        if (ladderCount == maxLadders) return;
        for (int end : {0, 1}) {
            Point p = ladder.entry[end];
            int base = cell(p);
            if (!base) return;
            float best = .78f;
            Index found = 0;
            for (int dy : {0,-width,width}) for (int dx : {0,-1,1}) {
                int c = base + dy + dx;
                Point q = center(c);
                float dist = (q - p).length(), z;
                if (dist >= best || !cell(q) || (q - ladder.center).length() < ladder.radius + .15f ||
                    !sample(q, ladder.floor[end], z)) continue;
                Index i = at(c, z, step);
                if (i && shaft[i]) continue;
                found = i ? i : add(c, z);
                best = dist;
            }
            if (!found) return;
            ladder.node[end] = found;
        }
        ladders[ladderCount++] = ladder;
        for (Index i : ladder.node) shaft[i] = ladderCount;
    }
    Index opposite(Index i) const {
        if (!shaft[i]) return 0;
        const auto& l = ladders[shaft[i] - 1];
        return l.node[i == l.node[0] ? 1 : 0];
    }
    template<class Sample>
    bool scan(int budget, Sample sample) {
        const int offset[] = {-1, 1, -width, width};
        while (scanned < count && budget-- > 0) {
            Index i = ++scanned;
            auto& n = nodes[i];
            for (int d = 0; d < 4; ++d) {
                if (n.links[d]) continue;
                int c = n.cell + offset[d];
                if (!cell(center(c))) continue;
                Index j = at(c, n.z, step);
                if (!j) {
                    float z;
                    if (!sample(center(c), n.z, z) || fabsf(z - n.z) > step) continue;
                    j = add(c, z);
                }
                if (!j) continue;
                n.links[d] = j;
                nodes[j].links[d ^ 1] = i;
                Index a = group(i), b = group(j);
                if (a != b) nodes[a > b ? a : b].group = a < b ? a : b;
            }
        }
        if (scanned != count) return false;
        for (int i = 1; i <= count; ++i) nodes[i].group = group(i);
        return true;
    }

    // A diagonal doorway can fit a player between two blocked grid
    // samples. Only connect separate floods after sweeping the entire gap.
    template<class Clear>
    void findPassages(Clear clear) {
        for (int i = 1; i <= count; ++i) {
            auto& a = nodes[i];
            if (a.group == 1 || (a.links[0] && a.links[1] && a.links[2] && a.links[3])) continue;
            int best = 11; // squared half-metre samples
            Index target = 0;
            for (int y = -3; y <= 3; ++y) for (int x = -3; x <= 3; ++x) {
                int distance = x*x + y*y;
                if (distance >= best) continue;
                int c = a.cell + width*y + x;
                if (c < 0 || c >= width*width || abs(c%width - a.cell%width) > 3) continue;
                Index j = at(c, a.z, step);
                if (!j || nodes[j].group >= a.group || passage[j]) continue;
                if (clear(center(a.cell), a.z, center(c), nodes[j].z)) {
                    target = j;
                    best = distance;
                }
            }
            if (target) {
                passage[i] = target;
                passage[target] = i;
            }
        }
    }

    // Some starts are on platforms with a one-way step down, for example
    // at Port Authority. Check both the crossing and the landing shaft.
    template<class Clear>
    void findExits(Clear clear) {
        const int offset[] = {-1, 1, -width, width};
        for (int i = 1; i <= count; ++i) {
            auto& n = nodes[i];
            for (int d = 0; d < 4 && !exits[i]; ++d) {
                if (n.links[d]) continue;
                for (int step = 1; step <= 3 && !exits[i]; ++step) {
                    int c = n.cell + step * offset[d];
                    if (c < 0 || c >= width * width || !cell(center(c))) break;
                    for (Index j = heads[c]; j; j = nodes[j].layer) {
                        auto& landing = nodes[j];
                        float drop = n.z - landing.z;
                        if (n.group == landing.group || drop < .45f || drop > 3.6f) continue;
                        if (clear(center(n.cell), n.z, center(c), landing.z)) {
                            exits[i] = j;
                            break;
                        }
                    }
                }
            }
        }
    }
};

struct ArenaRoute {
    using Index = Arena::Index;
    const Arena& map;
    Index next[Arena::limit + 1], queue[Arena::limit + 1];
    Index here, goal, landing = 0;
    float feet;
    float clock = 0, blocked[Arena::maxLadders] = {};
    float seenZ = 0, seenUntil = 0, searchUntil = 0;
    Index avoidCell = 0;
    float avoidUntil = 0;
    Index doorway = 0;
    float crossingUntil = 0;
    Point anchor{};
    float lastProgress = 0;
    explicit ArenaRoute(const Arena& arena) : map(arena), next{}, here(0), goal(0), feet(0) {}

    Point point(Index i) const { return map.center(map.nodes[i].cell); }
    Index nearest(Point p) const {
        Index local = map.at(map.cell(p), feet, .65f);
        if (local) return local;
        float best = 1.e9f;
        Index found = 0;
        for (int i = 1; i <= map.count; ++i) {
            Point d = point(i) - p;
            float dz = map.nodes[i].z - feet;
            float cost = d.x*d.x + d.y*d.y + dz*dz;
            if (cost < best) { found = i; best = cost; }
        }
        return found;
    }
    void locate(Point pos, float z) {
        feet = z;
        here = nearest(pos);
        // The nearest grid cell can be on the wrong side of a jamb
        // halfway through the passage. Keep steering toward the exit.
        if (doorway && (clock >= crossingUntil || (point(doorway) - pos).length() < .22f))
            doorway = 0;
        if (!doorway && goal && map.passage[here] && map.passage[here] == next[here]) {
            doorway = next[here];
            crossingUntil = clock + 1.6f;
        }
        if (goal && !next[here]) goal = 0;
    }
    bool contains(Point p) const { return map.at(map.cell(p), feet, .65f) != 0; }
    float heightAt(Point p) const { return map.nodes[nearest(p)].z; }

    // The two floods share scratch space. First find reachable destinations
    // from the current floor, then leave directions back to the chosen one.
    // An edge unavailable on the way out must also be absent on the way back.
    int flood(Index start) {
        for (int i = 1; i <= map.count; ++i) next[i] = 0;
        int end = 0;
        next[start] = start;
        queue[end++] = start;
        for (int k = 0; k < end; ++k) {
            Index i = queue[k];
            auto visit = [&](Index j) {
                if (!j || next[j] || j == avoidCell) return;
                next[j] = i;
                queue[end++] = j;
            };
            for (Index j : map.nodes[i].links) visit(j);
            visit(map.passage[i]);
            if (map.shaft[i] && blocked[map.shaft[i]-1] <= clock) visit(map.opposite(i));
        }
        return end;
    }
    void resetGoal() {
        goal = landing = doorway = 0;
        seenUntil = searchUntil = lastProgress = 0;
    }
    // A bot can turn back and forth around a corner without ever holding
    // forward long enough for Brain::recover. Watch net progress as well.
    bool stalled(Point pos, bool walking) {
        if (!walking || !lastProgress || (pos - anchor).length() > 1.4f) {
            anchor = pos;
            lastProgress = walking ? clock : 0;
        }
        if (!walking || clock - lastProgress < 3.f) return false;
        lastProgress = clock;
        doorway = 0;
        return true;
    }
    void route(Point p, int avoid = 0) {
        if (avoid && avoid != here) {
            avoidCell = avoid;
            avoidUntil = clock + 3;
        }
        if (clock >= avoidUntil || here == avoidCell) avoidCell = 0;
        // Radar gives no height. Look on our floor first, then investigate
        // a different accessible floor after an unsuccessful search.
        bool sighting = seenUntil > clock;
        bool sameArea = goal && !landing && (point(goal) - p).length() < 3;
        bool otherFloor = !sighting && sameArea && arrived(point(here));
        float searchZ = sighting ? seenZ : sameArea && !otherFloor ? map.nodes[goal].z : feet;
        int count = flood(here);
        float best = 1.e9f;
        goal = 0;
        for (int k = 0; k < count; ++k) {
            Index i = queue[k];
            auto& n = map.nodes[i];
            Point d = point(i) - p;
            float dz = fabsf(n.z - searchZ);
            float cost = d.x*d.x + d.y*d.y + (sighting || (sameArea && !otherFloor) ? dz : .11f * dz);
            if (otherFloor && dz < 1.5f) cost += 16;
            if (cost < best) { goal = i; best = cost; }
        }
        if (otherFloor && fabsf(map.nodes[goal].z - feet) > 1.5f) searchUntil = clock + 9;
        landing = 0;
        if (best > 4 && !otherFloor) {
            float bestExit = 1.e9f;
            for (int k = 0; k < count; ++k) {
                Index i = queue[k];
                Index j = map.exits[i];
                if (!j || next[j]) continue;
                float cost = (point(j) - p).length() + .25f * (point(i) - point(here)).length();
                if (cost < bestExit) {
                    bestExit = cost;
                    goal = i;
                    landing = j;
                }
            }
        }
        if (goal) flood(goal);
    }
    bool crossing(Index i) const {
        return goal && map.shaft[i] && next[i] == map.opposite(i);
    }
    bool arrived(Point p) const {
        return goal && !landing && fabsf(map.nodes[goal].z - feet) < .65f && (point(goal) - p).length() < .45f;
    }
    bool walkable(Point from, Point to) const {
        Index prior = map.at(map.cell(from), feet, .65f);
        if (!prior || !map.cell(to)) return false;
        Point delta = to - from;
        int steps = 1 + int(delta.length() * 4);
        for (int k = 1; k <= steps; ++k) {
            int c = map.cell(from + delta * (float(k) / steps));
            const auto& n = map.nodes[prior];
            if (n.cell == c) continue;
            int dx = c % Arena::width - n.cell % Arena::width;
            int dy = c / Arena::width - n.cell / Arena::width;
            Index x = dx ? n.links[dx > 0] : prior;
            Index y = dy ? n.links[2 + (dy > 0)] : prior;
            if (!x || !y) return false;
            prior = dy ? map.nodes[x].links[2 + (dy > 0)] : x;
            if (!prior || map.nodes[prior].cell != c) return false;
        }
        return true;
    }
    Point steer(Point pos) const {
        if (doorway) return point(doorway);
        if (!goal || !next[here]) return pos;
        if (crossing(here)) return point(here);
        if (map.passage[here] == next[here]) return point(next[here]);
        if (landing && (here == goal || (point(goal) - pos).length() < .32f)) return point(landing);
        Index j = next[here];
        for (int k = 0; k < 3 && j != goal; ++k) {
            if (crossing(j) || map.passage[j] == next[j] || !walkable(point(here), point(next[j]))) break;
            j = next[j];
        }
        return point(j);
    }
};
} // namespace duel
