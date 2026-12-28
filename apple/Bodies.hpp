// Game-thread only. A reservation is invisible until the original is unlinked.
// Allocation serials and synchronous invalidation isolate reused game slots.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>

namespace bodies {
constexpr int capacity = 32, drawLimit = 16, pendingLimit = 8;
constexpr int maxParts = 96, maxBytes = 4 << 20;
using Key = uintptr_t;

struct Point {
    float x, y, z;

    Point operator+(Point p) const { return {x + p.x, y + p.y, z + p.z}; }
    Point operator-(Point p) const { return {x - p.x, y - p.y, z - p.z}; }
    float squared() const { return x * x + y * y + z * z; }
};

inline Point read(const float* p) {
    return {p[0], p[1], p[2]};
}
inline void write(float* p, Point v) {
    p[0] = v.x;
    p[1] = v.y;
    p[2] = v.z;
}

template <int stride> Point rotate(const float* m, Point p) {
    auto row = [&](int i) {
        const float* a = m + i * stride;
        return a[0] * p.x + a[1] * p.y + a[2] * p.z;
    };
    return {row(0), row(1), row(2)};
}
inline Point transform(const float* m, Point p) {
    return rotate<4>(m, p) + Point{m[3], m[7], m[11]};
}

struct Camera {
    float view[12], projection[7];
    Point undoRotation(Point p) const {
        auto axis = [&](int i) { return view[i] * p.x + view[i + 4] * p.y + view[i + 8] * p.z; };
        return {axis(0), axis(1), axis(2)};
    }
    Point world(Point p) const { return undoRotation(p - Point{view[3], view[7], view[11]}); }
    bool valid() const {
        for (float f : view)
            if (!std::isfinite(f))
                return false;
        for (float f : projection)
            if (!std::isfinite(f))
                return false;
        return projection[0] == 0 && projection[1] > 0 && projection[3] > 0;
    }
    bool visible(Point p, float radius) const {
        if (p.z > radius)
            return false;
        auto inside = [&](float c, int i) {
            float s = projection[i], bias = projection[i + 1];
            return std::abs(c * s + p.z * bias) + p.z <=
                   radius * std::sqrt(s * s + (1 + std::abs(bias)) * (1 + std::abs(bias)));
        };
        return inside(p.x, 1) && inside(p.y, 3);
    }
};

struct Observation {
    int team, status, health;
    bool grounded, falling, attached, fading;
    bool valid() const {
        return team == 2 && status == 15 && health == 0 && grounded && !falling && !attached && fading;
    }
};

struct Actor {
    Key address = 0, floor = 0;
    uint64_t serial = 0;
    int reservation = -1;
    bool marked = false;
};

struct Entry {
    uint64_t serial = 0;
    Key floor = 0;
    Point position{};
    float radius = 0;
    bool confirmed = false;
};

struct Selection {
    int indices[drawLimit]{};
    int count = 0;
};

// The game normally has 26 slots. Failure to track a new actor is harmless.
template <class Pose> struct Cache {
    Actor actors[32]{};
    Entry entries[capacity]{};
    std::unique_ptr<Pose> poses[capacity];
    uint64_t nextSerial = 0;

    Actor* find(Key address) {
        if (address)
            for (auto& a : actors)
                if (a.address == address)
                    return &a;
        return nullptr;
    }

    void erase(int i) {
        entries[i] = {};
        poses[i].reset();
    }
    bool settled(const Actor& a, Point p) const {
        return a.floor && std::isfinite(p.squared()) &&
               (a.reservation < 0 || (p - entries[a.reservation].position).squared() <= 0.0001f);
    }
    void cancel(Actor& a) {
        if (a.reservation >= 0)
            erase(a.reservation);
        a.reservation = -1;
    }
    void forget(Key address) {
        if (auto* a = find(address)) {
            cancel(*a);
            *a = {};
        }
    }
    void spawn(Key address, int team) {
        forget(address);
        if (!address || team != 2)
            return;
        for (auto& a : actors)
            if (!a.address) {
                a.address = address;
                a.serial = ++nextSerial;
                break;
            }
    }
    void ground(Actor& a, Key floor) {
        if (a.floor != floor)
            cancel(a);
        a.floor = floor;
    }
    void unload(Key floor) {
        for (auto& a : actors)
            if (a.address && a.floor == floor)
                ground(a, 0);
        for (int i = 0; i < capacity; i++)
            if (entries[i].floor == floor)
                erase(i);
    }
    void reset() {
        for (auto& a : actors)
            a = {};
        for (int i = 0; i < capacity; i++)
            erase(i);
    }

    // Protect every visible entry, including those over the per-frame budget.
    int room(const Camera& camera) const {
        int victim = -1;
        float farthest = -1;
        for (int i = 0; i < capacity; i++) {
            const auto& e = entries[i];
            if (!e.serial)
                return i;
            Point eye = transform(camera.view, e.position);
            if (!e.confirmed || camera.visible(eye, e.radius))
                continue;
            float d = eye.squared();
            if (d > farthest || (d == farthest && victim >= 0 && e.serial < entries[victim].serial)) {
                victim = i;
                farthest = d;
            }
        }
        return victim;
    }
    bool reserve(Actor& a, const Camera& camera, Point p, float radius, std::unique_ptr<Pose> pose) {
        if (!pose || !a.floor || a.reservation >= 0 || !camera.valid())
            return false;
        int i = room(camera);
        if (i < 0)
            return false;
        entries[i] = {a.serial, a.floor, p, radius, false};
        poses[i] = std::move(pose);
        a.reservation = i;
        return true;
    }

    bool unlink(Key address) {
        auto* a = find(address);
        if (!a)
            return false;
        bool keep = a->marked && a->reservation >= 0;
        if (keep)
            entries[a->reservation].confirmed = true;
        else
            cancel(*a);
        *a = {};
        return keep;
    }

    Selection select(const Camera& camera) const {
        Selection out;
        if (!camera.valid())
            return out;
        float distances[capacity];
        int visible[capacity], n = 0;
        for (int i = 0; i < capacity; i++) {
            auto& e = entries[i];
            if (!e.confirmed)
                continue;
            Point eye = transform(camera.view, e.position);
            if (!camera.visible(eye, e.radius))
                continue;
            distances[i] = eye.squared();
            visible[n++] = i;
        }
        auto older = [&](int a, int b) { return entries[a].serial < entries[b].serial; };
        if (n > drawLimit) {
            std::partial_sort(visible, visible + drawLimit, visible + n, [&](int a, int b) {
                return distances[a] == distances[b] ? older(a, b) : distances[a] < distances[b];
            });
            n = drawLimit;
        }
        std::sort(visible, visible + n, older);
        out.count = n;
        std::copy_n(visible, n, out.indices);
        return out;
    }
};
} // namespace bodies
