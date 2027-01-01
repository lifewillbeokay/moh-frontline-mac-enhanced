#pragma once
#include <cmath>
#include <initializer_list>
#include <cstdint>

namespace duel {
struct Point {
    float x, y;
    Point operator-(Point p) const { return {x - p.x, y - p.y}; }
    Point operator+(Point p) const { return {x + p.x, y + p.y}; }
    Point operator*(float k) const { return {x * k, y * k}; }
    float length() const { return std::sqrt(x * x + y * y); }
};

// One connected floor per grid. The closed rim keeps every neighbor
// of a queued cell within the allocation.
template<int width, int height, int cellsPerMeter>
struct Grid {
    static constexpr int size = width * height;
    static constexpr float spacing = 1.f / cellsPerMeter, step = .30f;
    static_assert(size < 65536, "cell indices must fit");
    Point origin;
    float floor[size];
    bool open[size];
    uint16_t next[size], queue[size];
    int scanned, count;
    int goal;

    Point center(int i) const {
        return origin + Point{float(i % width), float(i / width)} * spacing;
    }
    bool interior(int i) const {
        return i >= width && i < size - width && i % width && i % width != width - 1;
    }
    int cell(Point p) const {
        p = (p - origin) * (1 / spacing);
        if (!(p.x >= 0 && p.x < width - 1 && p.y >= 0 && p.y < height - 1)) return 0;
        return int(p.y + .5f) * width + int(p.x + .5f);
    }
    bool contains(Point p) const { return open[cell(p)]; }
    float heightAt(Point p) const { return floor[cell(p)]; }
    void start(Point middle, Point pos, float z) {
        origin = middle - Point{width / 2, height / 2} * spacing;
        const int i = cell(pos);
        if (!interior(i)) return;
        queue[count++] = i;
        open[i] = true;
        floor[i] = z;
    }
    // Spread collision work over several frames from a verified landing.
    template<class Sample>
    bool scan(int budget, Sample sample) {
        while (scanned < count && budget-- > 0) {
            const int i = queue[scanned++];
            for (int j : {i - 1, i + 1, i - width, i + width}) {
                if (!interior(j) || open[j]) continue;
                float z;
                if (!sample(center(j), floor[i], z) || std::fabs(z - floor[i]) > step) continue;
                open[j] = true;
                floor[j] = z;
                queue[count++] = j;
            }
        }
        return scanned == count;
    }
    int nearest(Point p) const {
        const int i = cell(p);
        if (open[i]) return i;
        float best = 1.e9f;
        int result = 0;
        for (int j = 0; j < size; ++j) {
            if (!open[j]) continue;
            const auto d = center(j) - p;
            float cost = d.x * d.x + d.y * d.y;
            if (cost < best) { best = cost; result = j; }
        }
        return result;
    }
    // Flood backwards so steering can resume from any cell after a
    // sidestep, pickup or respawn. A jammed cell can be avoided on retry.
    void route(Point target, int avoid = 0) {
        goal = nearest(target);
        for (auto& link : next) link = 0;
        if (!goal) return;
        int end = 0;
        next[goal] = goal;
        queue[end++] = goal;
        for (int k = 0; k < end; ++k) {
            int i = queue[k];
            for (int j : {i - 1, i + 1, i - width, i + width}) {
                if (!open[j] || next[j] || j == avoid || std::fabs(floor[j] - floor[i]) > step) continue;
                next[j] = i;
                queue[end++] = j;
            }
        }
    }
    bool arrived(Point pos) const {
        return goal && (center(goal) - pos).length() < spacing * .9f;
    }
    // A combat step can cross several grid cells. Reject paths through
    // closed diagonal corners or between adjacent floors at different heights.
    bool walkable(Point from, Point to) const {
        int prior = cell(from);
        if (!open[prior] || !open[cell(to)]) return false;
        Point delta = to - from;
        int samples = 1 + int(delta.length() * (2 / spacing));
        for (int i = 1; i <= samples; ++i) {
            int at = cell(from + delta * (float(i) / samples));
            if (!open[at] || std::fabs(floor[at] - floor[prior]) > step) return false;
            if (at % width != prior % width && at / width != prior / width) {
                int dx = at % width - prior % width;
                if (!open[prior + dx] || !open[at - dx]) return false;
            }
            prior = at;
        }
        return true;
    }
    Point steer(Point pos) const {
        int i = nearest(pos);
        if (!i || !next[i]) return pos;
        // Look ahead on straights. Round a corner only if all the
        // intervening cells are open, including the inside of the turn.
        int j = next[i];
        for (int k = 0; k < 3 && j != goal; ++k) {
            int n = next[j];
            int dx = n % width - i % width;
            int dy = n / width - i / width;
            for (int x = 0; x <= std::abs(dx); ++x)
                for (int y = 0; y <= std::abs(dy); ++y)
                    if (!open[i + (dx < 0 ? -x : x) + width * (dy < 0 ? -y : y)])
                        return center(j);
            if (!walkable(center(i), center(n))) return center(j);
            j = n;
        }
        return center(j);
    }
};
using Streets = Grid<160, 256, 2>;
using Landing = Grid<36, 36, 5>;
} // namespace duel
