#pragma once

#include <stdint.h>

// Shared between the game module and the Mac renderer. Each call describes
// one already-sorted emitter. No game pointers survive the call.
namespace particles {
struct Vec {
    float x, y, z, w;
};

struct Emitter {
    Vec position, positionRange, velocity, velocityRange;
    Vec systemVelocity, systemAcceleration, acceleration;
    Vec start, startRange, end, endRange;
    Vec right, up, forward;
    Vec size; // width, width range, height, height range
    float angle, angleRange, growth;
    uint32_t rotate;
    Vec view[3];
    float projection[7];
    uint32_t preview;
    float turn[3][4];
};
struct Particle {
    uint32_t seed;
    float progress, age, systemAge, sine, cosine;
};
static_assert(sizeof(Emitter) == 24 * 16 && sizeof(Particle) == 24);

struct Timeline {
    int first, delay, rate;
    float last;
    float progressStep, ageStep, systemStep;
    Particle initial;
};

// The last of the eleven draws is the angle. The compiler folds the
// recurrence to one multiply-add. Unsigned wrap preserves all 32 seed bits.
constexpr uint32_t nextParticle(uint32_t seed) {
    for (int i = 0; i < 11; ++i) seed = 0x41c64e6du * seed + 0x3039u;
    return seed;
}

enum Result { Fallback, Rendered, Compare };
} // namespace particles

extern "C" particles::Result EnhancedParticles(particles::Emitter*, const particles::Timeline*,
                                                int* seed, int* count);
extern "C" void EnhancedParticlesEndCompare();
