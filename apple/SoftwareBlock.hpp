#pragma once

#include "Muffle.hpp"
#include <cmath>
#include <cstdint>
#include <cstring>

namespace mixer {

// Zero means no world position in the bank's private height field. Reserve
// one value outside ±90 degrees to distinguish a level source directly ahead.
constexpr int16_t levelSource = 9001;

struct SoftwareBlock {
    static constexpr int frames = 160, slots = 16;
    struct Voice {
        bool placed;
        uint16_t angle;
        int16_t height;
        float mono[frames];
    } voices[slots];
    Muffle filters[slots];
    float scratch[frames];

    float* dry(int slot, float* input, int samples) {
        if (unsigned(slot) >= slots || unsigned(samples) > frames) return input;
        return filters[slot].dry(input, scratch, samples);
    }

    int outputs;
    bool any;
    int32_t replacement[3][frames];

    void begin(int speakers) {
        outputs = speakers == 2 || speakers == 3 ? speakers : 0;
        any = false;
        for (auto& voice : voices) voice.placed = false;
    }

    // Observe the native mixer's actual contribution, including its ramps.
    // Leave the original output and wet send intact for bypass and failure.
    void before(int slot, float* const* out) {
        if (!outputs || unsigned(slot) >= slots || !voices[slot].placed) return;
        if (!any) std::memset(pan, 0, sizeof(pan));
        for (int c = 0; c < outputs; ++c)
            std::memcpy(prior[c], out[c], sizeof(prior[c]));
    }

    void after(int slot, float* const* out) {
        if (!outputs || unsigned(slot) >= slots || !voices[slot].placed) return;
        any = true;
        for (int i = 0; i < frames; ++i) {
            float power = 0, sum = 0;
            for (int c = 0; c < outputs; ++c) {
                float sample = out[c][i] - prior[c][i];
                pan[c][i] += sample;
                sum += sample;
                power += sample * sample;
            }
            voices[slot].mono[i] = std::copysign(std::sqrt(power), sum) / 32768.f;
        }
    }

    // Reproduce the bank mixer's final float-to-word clamp *after* removing
    // positional dry sends. Subtracting from an already clipped mix loses
    // the level of overlapping dialogue, music and reverb.
    void finish(float* const* out) {
        if (!any) return;
        for (int c = 0; c < outputs; ++c)
            for (int i = 0; i < frames; ++i) {
                int sample = int(out[c][i] - pan[c][i]);
                replacement[c][i] = sample < -32767 ? -32767 : sample > 32767 ? 32767 : sample;
            }
    }

private:
    float prior[3][frames], pan[3][frames];
};
} // namespace mixer
