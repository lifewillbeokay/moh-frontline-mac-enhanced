// A second test for player bullets that already touched a mortar's box.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace mortar {
inline bool eligible(bool campaign, bool multiplayer, const char* script) {
    return campaign && !multiplayer && script && !std::strcmp(script, "Mortar");
}

struct Vec {
    double x, y, z;
    Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
    double dot(Vec b) const { return x * b.x + y * b.y + z * b.z; }
    Vec cross(Vec b) const { return {y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x}; }
};

// The segment starts at the origin. Keep vertices relative to that start
// to preserve precision for thin parts far from the map origin.
struct Hit {
    double fraction = 2;
    Vec normal{};

    // Two-sided Möller–Trumbore. Repeated indices join several strips
    // with degenerate triangles. Winding does not affect the result.
    void test(Vec dir, Vec a, Vec b, Vec c) {
        Vec u = b - a, v = c - a;
        Vec p = dir.cross(v);
        double det = u.dot(p);
        if (std::abs(det) < 1e-12) return;
        double s = -a.dot(p) / det;
        if (s < -1e-8 || s > 1 + 1e-8) return;
        Vec q = u.cross(a);
        double t = dir.dot(q) / det;
        if (t < -1e-8 || s + t > 1 + 1e-8) return;
        double f = v.dot(q) / det;
        if (f < 0 || f > 1 || f >= fraction) return;
        fraction = f;
        normal = det > 0 ? u.cross(v) : v.cross(u);
    }
};

inline float coordinate(const uint8_t* p) {
    uint32_t bits = (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
    float value;
    std::memcpy(&value, &bits, sizeof(value));
    return value;
}

// InitDisplayList leaves positions and indices in GX byte order. Each
// vertex has four indices (position, normal, colour and texture). Reject
// unsupported or incomplete lists so the caller keeps the original hit.
template <class Transform>
bool trace(Hit& hit, Vec dir, const uint8_t* list, unsigned bytes, unsigned flags,
           const uint8_t* positions, unsigned count, Transform relative) {
    if (!list || !positions || !count || bytes < 0x34) return false;
    const bool strip = flags & 4;
    const unsigned stride = (flags & 1) ? 4 : 8;
    unsigned n = list[0x32] * 256u + list[0x33];
    if (list[0x31] != (strip ? 0x98 : 0x90) || n < 3 || (!strip && n % 3) || n > (bytes - 0x34) / stride)
        return false;
    Vec a{}, b{};
    auto* indices = list + 0x34;
    for (unsigned i = 0; i < n; ++i) {
        auto* entry = indices + i * stride;
        unsigned index = stride == 4 ? entry[0] : entry[0] * 256u + entry[1];
        if (index >= count) return false;
        auto* pos = positions + 12 * index;
        Vec c = relative(Vec{coordinate(pos), coordinate(pos + 4), coordinate(pos + 8)});
        if (!std::isfinite(c.dot(c))) return false;
        if (i >= 2 && (strip || i % 3 == 2)) hit.test(dir, a, b, c);
        a = b;
        b = c;
    }
    return true;
}
} // namespace mortar
