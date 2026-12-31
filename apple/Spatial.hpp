#pragma once

#include "SoftwareBlock.hpp"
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
// direct sound of a positioned mono voice goes to its own headphone input.
struct Direction {
    uint16_t angle{};
    bool positioned{};
    int16_t elevation{};
};

class Headphones {
public:
    static constexpr int frames = 160; // one AX mix at 32 kHz
    // Stable AX slot indices keep independent HRTF histories as voices move.
    static constexpr unsigned hardware = 64;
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
    void reset() { active = accepting = false; }

    bool begin() {
        if (!requested.load()) {
            reset();
            return false;
        }
        if (!active) {
            if (AudioUnitReset(unit, kAudioUnitScope_Global, 0)) return fail();
            time = {};
            time.mFlags = kAudioTimeStampSampleTimeValid;
            std::fill_n(placement, count, Direction{});
            active = true;
        }
        accepting = true;
        softwareCount = 0;
        failed = false;
        std::memset(input, 0, sizeof(input));
        std::memset(dry, 0, sizeof(dry));
        return true;
    }

    Bus& direct() {
        std::memset(voice, 0, sizeof(voice));
        return voice;
    }

    // Submit one voice per bus. Keep the original dry mix available for
    // this block until both parameter updates and rendering have succeeded.
    void add(unsigned index, Direction direction) {
        for (int c = 0; c < 3; ++c)
            for (int i = 0; i < frames; ++i) dry[c][i] += voice[c][i];
        if (!position(index, direction)) return;
        for (int i = 0; i < frames; ++i) {
            float l = voice[0][i], r = voice[1][i], s = voice[2][i];
            input[index][i] = std::copysign(std::sqrt(l*l + r*r + s*s), l+r+s) / 32768.0f;
        }
    }

    // The sound worker has already returned a complete, clamped native mix
    // through aux A. Copy the matching dry voices before the worker wakes.
    // Only apply the change to the aux return if the whole render succeeds.
    void software(const SoftwareBlock& block, int32_t* const* aux) {
        static_assert(frames == SoftwareBlock::frames);
        if (!accepting || !block.any || (block.outputs != 2 && block.outputs != 3)) return;
        for (unsigned i = 0; i < SoftwareBlock::slots; ++i) {
            const auto& v = block.voices[i];
            if (!v.placed) continue;
            if (!position(hardware + i, {v.angle, true, v.height})) return;
            std::memcpy(input[hardware + i], v.mono, sizeof(v.mono));
            ++softwareCount;
        }
        // Driver order is R,L for stereo or R,S,L for surround.
        std::memset(correction, 0, sizeof(correction));
        for (int c = 0; c < block.outputs; ++c) {
            int channel = (c + 1) % block.outputs;
            for (int i = 0; i < frames; ++i)
                correction[channel][i] = block.replacement[c][i] - aux[channel][i];
        }
    }

    // Keep the original direct sends until the entire render has succeeded.
    // The regular stereo limiter still handles the complete mix afterwards.
    int finish(Bus& main) {
        accepting = false;
        struct Stereo {
            UInt32 count;
            AudioBuffer channels[2];
        } buffers{2, {{1, sizeof(left), left}, {1, sizeof(right), right}}};
        AudioUnitRenderActionFlags flags = 0;
        if (failed || AudioUnitRender(unit, &flags, &time, 0, frames, reinterpret_cast<AudioBufferList*>(&buffers))) {
            fail();
            for (int c = 0; c < 3; ++c)
                for (int i = 0; i < frames; ++i) main[c][i] += dry[c][i];
            return 0;
        }
        time.mSampleTime += frames;
        if (softwareCount)
            for (int c = 0; c < 3; ++c)
                for (int i = 0; i < frames; ++i) main[c][i] += correction[c][i];
        if (flags & kAudioUnitRenderAction_OutputIsSilence) return softwareCount;
        for (int i = 0; i < frames; ++i) {
            main[0][i] += int32_t(left[i] * 32768.0f);
            main[1][i] += int32_t(right[i] * 32768.0f);
        }
        return softwareCount;
    }

private:
    Bus dry{}, voice{}, correction{};
    bool accepting{};
    int softwareCount{};
    static constexpr unsigned count = hardware + SoftwareBlock::slots;
    Direction placement[count]{};
    bool failed{};
    AudioUnit unit{};
    AudioTimeStamp time{};
    std::atomic<bool> requested{false};
    bool active{};
    float input[count][frames]{};
    float left[frames]{}, right[frames]{};

    bool position(unsigned index, Direction next) {
        if (failed || index >= count) {
            failed = true;
            return false;
        }
        next.elevation = std::clamp<int>(next.elevation, -9000, 9000);
        if (std::abs(next.elevation) == 9000) next.angle = 0;
        auto& last = placement[index];
        if (!last.positioned || last.angle != next.angle || last.elevation != next.elevation) {
            const int az = next.angle > 32768 ? int(next.angle) - 65536 : next.angle;
            if (AudioUnitSetParameter(unit, kSpatialMixerParam_Azimuth, kAudioUnitScope_Input,
                                      index, az * (360.0f / 65536), 0) ||
                AudioUnitSetParameter(unit, kSpatialMixerParam_Elevation, kAudioUnitScope_Input,
                                      index, next.elevation / 100.0f, 0)) {
                failed = true;
                return false;
            }
            last = {next.angle, true, next.elevation};
        }
        return true;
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
        for (unsigned i = 0; i < count; ++i) {
            auto param = [&](AudioUnitParameterID id, float value) {
                return AudioUnitSetParameter(unit, id, kAudioUnitScope_Input, i, value, 0) == noErr;
            };
            if (!set(kAudioUnitProperty_StreamFormat, i, format) ||
                !set(kAudioUnitProperty_SetRenderCallback, i, callback) ||
                !set(kAudioUnitProperty_SpatializationAlgorithm, i, UInt32(kSpatializationAlgorithm_HRTFHQ)) ||
                !set(kAudioUnitProperty_SpatialMixerRenderingFlags, i,
                     UInt32(kSpatialMixerRenderingFlags_InterAuralDelay)) ||
                !param(kSpatialMixerParam_Azimuth, 0) || !param(kSpatialMixerParam_Elevation, 0) ||
                !param(kSpatialMixerParam_Distance, 1) ||
                !param(kSpatialMixerParam_Gain, 0) || !param(kSpatialMixerParam_ReverbBlend, 0)) return false;
        }
        return AudioUnitInitialize(unit) == noErr;
    }
};
} // namespace mixer
