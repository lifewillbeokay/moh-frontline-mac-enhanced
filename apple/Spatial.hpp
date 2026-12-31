#pragma once

#include <AudioToolbox/AudioToolbox.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace mixer {

// Azimuth is in turns / 65536. Elevation is signed hundredths of a degree.
// Preserve the game's attenuation, pitch, envelopes and reverb. Only the
// direct sound of a positioned mono voice goes to the virtual speakers.
struct Direction {
    uint16_t angle{};
    bool positioned{};
    int16_t elevation{};
};

class Headphones {
public:
    static constexpr int frames = 160; // one AX mix at 32 kHz
    using Bus = int32_t[3][frames];

    // Called on the UI thread, or before starting a headless run. Publish
    // only after setup. The unit lives with the host across level reboots.
    bool enable(bool on) {
        if (on && !unit && !open()) {
            if (unit) AudioComponentInstanceDispose(unit);
            unit = nullptr;
            return false;
        }
        requested.store(on);
        return true;
    }

    // Only the serialized game-side AX mixer touches rendering state.
    bool enabled() const { return requested.load(); }
    void reset() { active = false; }

    bool begin() {
        if (!requested.load()) {
            reset();
            return false;
        }
        if (!active) {
            if (AudioUnitReset(unit, kAudioUnitScope_Global, 0)) return fail();
            time = {};
            time.mFlags = kAudioTimeStampSampleTimeValid;
            active = true;
        }
        std::memset(input, 0, sizeof(input));
        std::memset(dry, 0, sizeof(dry));
        return true;
    }

    Bus& direct() {
        std::memset(voice, 0, sizeof(voice));
        return voice;
    }

    // Distribute a mono signal between adjacent directions. Fade changes
    // over one block so a moving voice never jumps between speakers.
    void add(uint16_t angle, Direction& previous, int16_t elevation = 0) {
        // The three direct sends are copies of the same mono signal.
        // Recover its signed magnitude after the original sample ramps.
        for (int c = 0; c < 3; ++c)
            for (int i = 0; i < frames; ++i) dry[c][i] += voice[c][i];
        auto mono = [&](int i) {
            float l = voice[0][i], r = voice[1][i], s = voice[2][i];
            return std::copysign(std::sqrt(l * l + r * r + s * s), l + r + s) / 32768.0f;
        };
        const Placement target = place(angle, elevation);
        if (previous.positioned && (previous.angle != angle || previous.elevation != elevation)) {
            const Placement old = place(previous.angle, previous.elevation);
            for (int i = 0; i < frames; ++i) {
                float t = float(i + 1) / frames;
                float x = mono(i);
                old.send(i, x * (1 - t));
                target.send(i, x * t);
            }
        } else {
            for (int i = 0; i < frames; ++i) target.send(i, mono(i));
        }
        previous = {angle, true, elevation};
    }

    // Keep the original direct sends until the entire render has succeeded.
    // The regular stereo limiter still handles the complete mix afterwards.
    void finish(Bus& main) {
        struct Stereo {
            UInt32 count;
            AudioBuffer channels[2];
        } buffers{2, {{1, sizeof(left), left}, {1, sizeof(right), right}}};
        AudioUnitRenderActionFlags flags = 0;
        if (AudioUnitRender(unit, &flags, &time, 0, frames, reinterpret_cast<AudioBufferList*>(&buffers))) {
            fail();
            for (int c = 0; c < 3; ++c)
                for (int i = 0; i < frames; ++i) main[c][i] += dry[c][i];
            return;
        }
        time.mSampleTime += frames;
        if (flags & kAudioUnitRenderAction_OutputIsSilence) return;
        for (int i = 0; i < frames; ++i) {
            main[0][i] += int32_t(left[i] * 32768.0f);
            main[1][i] += int32_t(right[i] * 32768.0f);
        }
    }

private:
    Bus dry{}, voice{};
    // Keep the original horizon, add two rings at +/-45 degrees and a
    // single direction at each pole where azimuth has no meaning.
    static constexpr int ring = 16;
    static constexpr int count = 3 * ring + 2;
    AudioUnit unit{};
    AudioTimeStamp time{};
    std::atomic<bool> requested{false};
    bool active{};
    float input[count][frames]{};
    float left[frames]{}, right[frames]{};

    struct Pair {
        float* a;
        float* b;
        float blend;
        void send(int i, float x) const {
            a[i] += x * (1 - blend);
            b[i] += x * blend;
        }
    };
    struct Placement {
        Pair lower, upper;
        float weight;
        void send(int i, float x) const {
            lower.send(i, x * (1 - weight));
            if (weight) upper.send(i, x * weight);
        }
    };

    Placement place(uint16_t angle, int elevation) {
        constexpr int width = 65536 / ring;
        const int index = angle / width;
        auto pair = [&](int base) {
            return Pair{input[base + index], input[base + (index + 1) % ring],
                        float(angle % width) / width};
        };
        const auto side = pair(elevation > 0 ? ring : 2 * ring);
        const int height = std::min(std::abs(elevation), 9000);
        if (height <= 4500) return {pair(0), side, float(height) / 4500};
        auto* pole = input[3 * ring + (elevation < 0)];
        return {side, {pole, pole, 0}, float(height - 4500) / 4500};
    }

    bool fail() {
        requested.store(false);
        reset();
        std::fprintf(stderr, "[spatial] Render failed, reverting to the original mix\n");
        return false;
    }

    static OSStatus supply(void* context, AudioUnitRenderActionFlags*, const AudioTimeStamp*,
                           UInt32 bus, UInt32 n, AudioBufferList* data) {
        if (bus >= count || n != frames || !data || data->mNumberBuffers != 1) return kAudio_ParamError;
        auto& b = data->mBuffers[0];
        auto* samples = static_cast<Headphones*>(context)->input[bus];
        if (!b.mData) b.mData = samples;
        else if (b.mDataByteSize >= frames * sizeof(float))
            std::memcpy(b.mData, samples, frames * sizeof(float));
        else return kAudio_ParamError;
        b.mDataByteSize = frames * sizeof(float);
        return noErr;
    }

    bool open() {
        AudioComponentDescription desc{kAudioUnitType_Mixer, kAudioUnitSubType_SpatialMixer,
                                       kAudioUnitManufacturer_Apple, 0, 0};
        auto component = AudioComponentFindNext(nullptr, &desc);
        if (!component || AudioComponentInstanceNew(component, &unit)) return false;
        auto set = [&](AudioUnitPropertyID id, UInt32 bus, const auto& value) {
            return AudioUnitSetProperty(unit, id, kAudioUnitScope_Input, bus, &value, sizeof(value)) == noErr;
        };
        AudioStreamBasicDescription format{
            32000, kAudioFormatLinearPCM,
            UInt32(kAudioFormatFlagsNativeFloatPacked) | kAudioFormatFlagIsNonInterleaved,
            4, 1, 4, 2, 32, 0};
        if (!set(kAudioUnitProperty_ElementCount, 0, UInt32(count)) ||
            AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output,
                                 0, &format, sizeof(format))) return false;
        format.mChannelsPerFrame = 1;
        AURenderCallbackStruct callback{supply, this};
        for (int i = 0; i < count; ++i) {
            auto param = [&](AudioUnitParameterID id, float value) {
                return AudioUnitSetParameter(unit, id, kAudioUnitScope_Input, i, value, 0) == noErr;
            };
            const int az = i >= 3 * ring ? 0 : i % ring;
            const float degrees = (az > ring / 2 ? az - ring : az) * (360.0f / ring);
            constexpr float heights[] = {0, 45, -45, 90, -90};
            const float elevation = heights[i >= 3 * ring ? i - 3 * ring + 3 : i / ring];
            if (!set(kAudioUnitProperty_StreamFormat, i, format) ||
                !set(kAudioUnitProperty_SetRenderCallback, i, callback) ||
                !set(kAudioUnitProperty_SpatializationAlgorithm, i, UInt32(kSpatializationAlgorithm_HRTFHQ)) ||
                !set(kAudioUnitProperty_SpatialMixerRenderingFlags, i,
                     UInt32(kSpatialMixerRenderingFlags_InterAuralDelay)) ||
                !param(kSpatialMixerParam_Azimuth, degrees) || !param(kSpatialMixerParam_Elevation, elevation) ||
                !param(kSpatialMixerParam_Distance, 1) ||
                !param(kSpatialMixerParam_Gain, 0) || !param(kSpatialMixerParam_ReverbBlend, 0)) return false;
        }
        return AudioUnitInitialize(unit) == noErr;
    }
};
} // namespace mixer
