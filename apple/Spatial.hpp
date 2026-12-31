#pragma once

#include <AudioToolbox/AudioToolbox.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace mixer {

// The game gives us a horizontal angle in turns / 65536. Preserve its own
// attenuation, pitch, envelopes and reverb. Only the direct sound of a
// positioned mono voice gets rendered through the virtual speakers.
struct Direction {
    uint16_t angle{};
    bool positioned{};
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
    void add(uint16_t angle, Direction& previous) {
        // The three direct sends are copies of the same mono signal.
        // Recover its signed magnitude after the original sample ramps.
        for (int c = 0; c < 3; ++c)
            for (int i = 0; i < frames; ++i) dry[c][i] += voice[c][i];
        auto mono = [&](int i) {
            float l = voice[0][i], r = voice[1][i], s = voice[2][i];
            return std::copysign(std::sqrt(l * l + r * r + s * s), l + r + s) / 32768.0f;
        };
        const Pair target = pair(angle);
        if (previous.positioned && previous.angle != angle) {
            const Pair old = pair(previous.angle);
            for (int i = 0; i < frames; ++i) {
                float t = float(i + 1) / frames;
                float x = mono(i);
                old.send(i, x * (1 - t));
                target.send(i, x * t);
            }
        } else {
            for (int i = 0; i < frames; ++i) target.send(i, mono(i));
        }
        previous = {angle, true};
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
    static constexpr int count = 16;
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
    Pair pair(uint16_t angle) {
        constexpr int width = 65536 / count;
        const int index = angle / width;
        return {input[index], input[(index + 1) % count], float(angle % width) / width};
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
            const float degrees = (i > count / 2 ? i - count : i) * (360.0f / count);
            if (!set(kAudioUnitProperty_StreamFormat, i, format) ||
                !set(kAudioUnitProperty_SetRenderCallback, i, callback) ||
                !set(kAudioUnitProperty_SpatializationAlgorithm, i, UInt32(kSpatializationAlgorithm_HRTFHQ)) ||
                !set(kAudioUnitProperty_SpatialMixerRenderingFlags, i,
                     UInt32(kSpatialMixerRenderingFlags_InterAuralDelay)) ||
                !param(kSpatialMixerParam_Azimuth, degrees) || !param(kSpatialMixerParam_Distance, 1) ||
                !param(kSpatialMixerParam_Gain, 0) || !param(kSpatialMixerParam_ReverbBlend, 0)) return false;
        }
        return AudioUnitInitialize(unit) == noErr;
    }
};
} // namespace mixer
