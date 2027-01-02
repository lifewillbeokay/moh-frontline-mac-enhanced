// Pure geometry over a single read-only compartment strip. No game objects,
// persistent pointers or state to record while walking the vertices.
#include "PropCollision.hpp"

namespace rubble {
using prop_collision::Vec;

double firstHit(const uint8_t* list, unsigned bytes, const uint8_t* positions, unsigned count,
                Vec start, Vec dir) {
    prop_collision::Hit hit;
    constexpr unsigned byteStrip = 4 | 1; // PropCollision strip and byte index flags
    bool valid = prop_collision::triangles(list, bytes, byteStrip, positions, count,
        [&](Vec p) { return p - start; },
        [&](Vec a, Vec b, Vec c) { hit.test(dir, a, b, c); });
    return valid ? hit.fraction : -1;
}
} // namespace rubble
