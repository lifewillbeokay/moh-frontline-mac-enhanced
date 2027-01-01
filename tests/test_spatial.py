"""Check the real macOS spatial unit without a device, game, or microphone."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include <AudioToolbox/AudioToolbox.h>
#include <cassert>
#include <chrono>
#include <array>

// Force one render failure after successful setup.
static bool simulateFailure, rejectDirection;
static auto parameter = AudioUnitSetParameter;
static float bearing[80], height[80];
static OSStatus setParameter(AudioUnit unit, AudioUnitParameterID id, AudioUnitScope scope,
                             AudioUnitElement bus, float value, UInt32 offset) {
    if (rejectDirection && id == kSpatialMixerParam_Elevation) return kAudio_ParamError;
    OSStatus status = parameter(unit, id, scope, bus, value, offset);
    if (!status && scope == kAudioUnitScope_Input) {
        assert(bus < 80);
        if (id == kSpatialMixerParam_Azimuth) bearing[bus] = value;
        if (id == kSpatialMixerParam_Elevation) height[bus] = value;
    }
    return status;
}
#define AudioUnitSetParameter setParameter
static auto render = AudioUnitRender;
#define AudioUnitRender(...) (simulateFailure ? kAudio_ParamError : render(__VA_ARGS__))
#include "Spatial.hpp"
#undef AudioUnitRender
#undef AudioUnitSetParameter

using mixer::Headphones;
using Clock = std::chrono::steady_clock;

int main() {
    Headphones h;
    assert(!h.enabled() && !h.begin());
    assert(h.enable(true));
    assert(h.begin());
    Headphones::Bus main{};
    h.direct()[1][159] = 14000;
    h.add(0, {0x4000, true});
    h.finish(main);
    // A restore discards audio from the previous timeline.
    h.reset();
    assert(h.begin());
    std::memset(main, 0, sizeof(main));
    h.finish(main);
    for (auto& channel : main)
        for (int x : channel) assert(x == 0);

    // Render the same impulse through the real AU, with no device and no
    // changes to the dry signal. Silence between runs drains the filter.
    auto impulse = [&](uint16_t angle, int16_t elevation) {
        std::array<double, Headphones::frames * 2> out{};
        for (int n = 0; n < 4; ++n) {
            std::memset(main, 0, sizeof(main));
            assert(h.begin());
            if (n == 3) {
                h.direct()[0][8] = 12000;
                h.add(0, {angle, true, elevation});
            }
            h.finish(main);
        }
        for (int i = 0; i < Headphones::frames; ++i)
            for (int c = 0; c < 2; ++c) out[2*i+c] = main[c][i];
        return out;
    };
    auto similarity = [](const auto& a, const auto& b) {
        double dot = 0, aa = 0, bb = 0;
        for (int i = 0; i < int(a.size()); ++i) {
            dot += a[i] * b[i];
            aa += a[i] * a[i];
            bb += b[i] * b[i];
        }
        assert(aa > 0 && bb > 0);
        return dot / std::sqrt(aa * bb);
    };
    for (int az = 0; az < 65536; az += 8192) {
        const auto up = impulse(az, 4500);
        const auto down = impulse(az, -4500);
        const auto level = impulse(az, 0);
        const auto c = similarity(up, down);
        printf("bearing %g, +45/-45 correlation %.5f, +45/level %.5f, -45/level %.5f\n",
               az * 360.0 / 65536, c, similarity(up, level), similarity(down, level));
        assert(c < 0.999 && similarity(up, level) < 0.999 && similarity(down, level) < 0.999);
    }
    assert(similarity(impulse(0, 9000), impulse(0, -9000)) < 0.999);
    assert(similarity(impulse(0, 9000), impulse(0x8000, 9000)) > 0.999);
    const auto shallow = similarity(impulse(7825, 685), impulse(7825, 0));
    printf("dockyard +6.85/level correlation %.6f\n", shallow);
    assert(shallow < 0.9999);

    // A full sweep between the old grid points, including signed wrap.
    // Distinct voices on the same block must keep their own exact angles.
    for (int j = 0; j < 16; ++j) {
        const int angle = 4096*j + 2048;
        assert(h.begin());
        for (unsigned i : {0u, 17u, Headphones::hardware - 1}) {
            h.direct()[0][0] = 1000;
            h.add(i, {uint16_t(angle + i), true, int16_t(2250 - 71 * int(i))});
            const float degrees = (j < 8 ? j : j - 16) * 22.5f + 11.25f + i * (360.f / 65536);
            assert(std::abs(bearing[i] - degrees) < 0.0001f);
            assert(std::abs(height[i] - (2250 - 71 * int(i)) / 100.f) < 0.0001f);
        }
        h.finish(main);
    }

    // The original aux mix includes software dialogue plus non-positional
    // voices and reverb. Check stereo and surround with an overlapping peak
    // that was clipped by the original output stage.
    mixer::SoftwareBlock block{};
    for (int outputs : {2, 3}) {
        float data[3][160]{};
        float* out[] = {data[0], data[1], data[2]};
        int32_t* aux[] = {main[0], main[1], main[2]};
        block.begin(outputs);
        data[0][66] = 29000;
        data[1][66] = -1300;
        data[2][66] = 140;
        auto& a = block.voices[0];
        auto& b = block.voices[15];
        a.placed = b.placed = true;
        a.angle = 16384;
        b.angle = 49152;
        b.height = -1250;
        block.before(0, out);
        data[0][66] += 12000;
        block.after(0, out);
        block.before(15, out);
        data[outputs - 1][66] -= 4000;
        block.after(15, out);
        // Wet return and center-panned voices are mixed after capture.
        data[0][66] += 100;
        block.finish(out);
        assert(a.mono[66] == 12000/32768.f && b.mono[66] == -4000/32768.f);
        assert(block.replacement[0][66] == 29100);
        for (bool fail : {false, true}) {
            h.reset();
            assert(h.enable(true) && h.begin());
            std::memset(main, 0, sizeof(main));
            for (int c = 0; c < outputs; ++c)
                main[(c+1)%outputs][66] = std::clamp(int(data[c][66]), -32767, 32767);
            Headphones::Bus original;
            std::memcpy(original, main, sizeof(main));
            h.software(block, aux);
            simulateFailure = fail;
            int count = h.finish(main);
            simulateFailure = false;
            if (fail) {
                assert(!count && !std::memcmp(original, main, sizeof(main)));
            } else {
                assert(count == 2 && main[1][66] == 29100);
                assert(main[0][66] == (outputs == 2 ? -1300 : 140));
                assert(main[2][66] == (outputs == 2 ? 0 : -1300));
                assert(bearing[64] == 90 && bearing[79] == -90 && height[79] == -12.5);
            }
        }
        block.begin(1);
        assert(!block.outputs && !block.any && !a.placed && !b.placed);
    }
    assert(h.enable(true));

    constexpr int blocks = 1200;
    double times[blocks];
    int64_t energy[2]{};
    for (int step = 0; step < blocks; ++step) {
        std::memset(main, 0, sizeof(main));
        auto start = Clock::now();
        assert(h.begin());
        for (int i = 0; i < 48; ++i) {
            auto& voice = h.direct();
            voice[i % 3][(step * 7 + i * 11) % 160] = i % 2 ? -1500 : 1500;
            h.add(i, {uint16_t(step * 149 + i * 1365), true,
                  int16_t((step * 41 + i * 877) % 18001 - 9000)});
        }
        block.begin(2);
        float data[2][160]{};
        float* out[] = {data[0], data[1]};
        for (int slot = 0; slot < mixer::SoftwareBlock::slots; ++slot) {
            auto& source = block.voices[slot];
            source.placed = true;
            source.angle = uint16_t(101 * step + slot * 4096);
            source.height = int16_t((step * 23 + slot * 551) % 18001 - 9000);
            block.before(slot, out);
            data[slot % 2][(step + slot * 7) % 160] = 500.f;
            block.after(slot, out);
        }
        block.finish(out);
        int32_t* aux[] = {main[0], main[1], main[2]};
        for (int c = 0; c < 2; ++c)
            for (int i = 0; i < 160; ++i) main[c][i] = int32_t(data[1-c][i]);
        h.software(block, aux);
        assert(h.finish(main) == mixer::SoftwareBlock::slots);
        times[step] = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
        for (int c = 0; c < 2; ++c)
            for (int x : main[c]) energy[c] += int64_t(x) * x;
        for (int x : main[2]) assert(x == 0);
    }
    assert(energy[0] && energy[1]);
    std::sort(times, times + blocks);
    printf("48 AX + 16 software moving voices, 5 ms blocks, median %.0f us, p99 %.0f us, max %.0f us\n",
           times[blocks / 2], times[blocks * 99 / 100], times[blocks - 1]);

    assert(h.begin());
    std::memset(main, 0, sizeof(main));
    main[0][1] = 900;
    h.direct()[0][1] = -150;
    h.add(0, {0xc000, true});
    h.direct()[2][2] = 500;
    h.add(1, {0x8000, true});
    simulateFailure = true;
    h.finish(main);
    assert(main[0][1] == 750 && main[2][2] == 500);
    assert(!h.enabled() && !h.begin());
    simulateFailure = false;
    assert(h.enable(true) && h.begin());
    h.finish(main);
    // A partially failed position change must restore every original send.
    assert(h.begin());
    std::memset(main, 0, sizeof(main));
    h.direct()[1][0] = 765;
    h.add(0, {123, true});
    rejectDirection = true;
    h.direct()[0][2] = -400;
    h.add(1, {234, true, 12});
    h.finish(main);
    assert(!h.enabled() && main[1][0] == 765 && main[0][2] == -400);
    rejectDirection = false;
    assert(h.enable(false) && !h.begin());
}
"""


@unittest.skipUnless(sys.platform == "darwin", "Apple Spatial Mixer requires macOS")
class SpatialTests(unittest.TestCase):
    def test_headphone_reset_stress_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "spatial"
            subprocess.run(
                ["clang++", "-std=c++20", "-O3", "-I", ROOT / "apple", "-x", "c++", "-",
                 "-framework", "AudioToolbox", "-o", binary], text=True, input=CHECK, check=True,
            )
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
