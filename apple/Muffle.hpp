// Filter the direct send only. No effect on envelopes, reverb or voice lifetime.
#pragma once

namespace mixer {
struct Muffle {
    int handle = -1;
    bool blocked{};
    static constexpr int fade = 640;
    int amount{};
    float low{};

    void set(int id, bool closed) {
        // A new sound behind a wall must start muffled, including its attack.
        if (id != handle) {
            handle = id;
            amount = closed ? fade : 0;
            low = 0;
        }
        blocked = closed;
    }

    // At 32 kHz, a one-pole low pass near 1.5 kHz and -8 dB at DC.
    // Crossfade in 20 ms as a door swings or the listener turns a corner.
    template<class T> T* dry(T* input, T* output, int frames) {
        if (!blocked && amount == 0) return input;
        for (int i = 0; i < frames; ++i) {
            float sample = float(input[i]);
            low += .25f * (sample - low);
            if (blocked && amount < fade) ++amount;
            if (!blocked && amount > 0) --amount;
            output[i] = T(sample + (amount * (1.f / fade)) * (.4f * low - sample));
        }
        if (amount == 0) low = 0;
        return output;
    }
};
} // namespace mixer
