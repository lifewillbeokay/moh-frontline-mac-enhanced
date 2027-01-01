"""Exercise the built game's speaker table, DSP gains and host mixer without a device."""
import math
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".build"

GAME = r"""
#include "satospkr.c"
#include "sdspmix.c"
SNDGS sndgs;
extern "C" void pan(int speakers, int angle, AXVPB* voice, s16* gains) {
    auto& caps = sndgs.opts.caps;
    caps.speakers = speakers;
    caps.speakerAz[1][0] = caps.speakerAz[2][0] = 0x4000;
    caps.speakerAz[1][1] = caps.speakerAz[2][2] = 0xc000;
    caps.speakerAz[2][1] = 0x8000;
    SNDI_precalcaztospkrvol();
    SNDI_aztospkrvol(angle, gains);
    SNDDRV_DSPMixerInit(speakers);
    __MIXChannel[0].axvpb = voice;
    SNDDRV_DSPMixerSetPan(voice, (u16*)gains);
    SNDDRV_DSPMixerUpdate();
    SNDDRV_DSPMixerUpdate();
}
"""

HOST = r"""
#include "audio.cpp"
#include <cmath>
#include <cassert>
extern "C" bool EnhancedMissionEnabled() { return true; }
extern "C" void pan(int, int, AXVPB*, s16*);

// Route a software impulse with the actual bank panner gains. Also report
// the original aux return to compare against the unmodified stereo path.
void software(int i, const s16* gains) {
    mixer::SoftwareBlock block{};
    block.begin(2);
    auto& voice = block.voices[15];
    voice.placed = true;
    voice.angle = uint16_t(i << 8);
    float r[160]{}, l[160]{};
    float* out[] = {r, l};
    block.before(15, out);
    // Align with the resampled AX impulse in the fixture below.
    r[47] = gains[0] * 0.5f;
    l[47] = gains[1] * 0.5f;
    block.after(15, out);
    block.finish(out);
    printf("5 %d %d %d\n", i, int(l[47]), int(r[47]));

    mixer::Headphones::Bus main{};
    int32_t* aux[] = {main[0], main[1], main[2]};
    for (int n = 0; n < 3; ++n) {
        assert(g_headphones.begin());
        g_headphones.finish(main);
    }
    std::memset(main, 0, sizeof(main));
    main[0][47] = int(l[47]);
    main[1][47] = int(r[47]);
    assert(g_headphones.begin());
    EnhancedSoftwareMix(&block, aux);
    assert(g_headphones.finish(main) == 1);
    assert(!main[0][47] && !main[1][47]);
    printf("6 %d", i);
    for (int j = 0; j < 160; ++j) printf(" %d %d", main[0][j], main[1][j]);
    puts("");
}
int main() {
    assert(!g_headphones.begin());
    assert(EnhancedSpatialAudio(true));
    for (int channels : {2, 3, 4}) {
        for (int i = 0; i < 256; i++) {
            AXVPB v{};
            s16 gains[3]{};
            pan(channels == 4 ? 2 : channels, i << 8, &v, gains);
            if (channels == 2) software(i, gains);
            v.pb.ve.currentVolume = 32768;
            v.pb.src.ratioHi = 1;
            v.pb.src.last_samples[2] = 16000;
            std::memset(g_bus, 0, sizeof(g_bus));
            EnhancedDirection(&v, uint16_t(i << 8), true);
            if (channels == 4) {
                // Drain the previous impulse before sending a new one.
                for (int n = 0; n < 3; ++n) {
                    assert(g_headphones.begin());
                    g_headphones.finish(g_bus[kMain]);
                }
                std::memset(g_bus, 0, sizeof(g_bus));
                assert(g_headphones.begin());
                // The AX decoder, envelope, ramps and reverb send still advance identically.
                v.pb.mix.vAuxAL = 12000;
                v.pb.mix.vDeltaAuxAL = 3;
                AXPB control = v.pb;
                AXPB muffled = v.pb;
                MixVoice(control, 0, false);
                const int attack[] = {g_bus[kMain][0][0], g_bus[kMain][1][0], g_bus[kMain][2][0]};
                assert(attack[0] || attack[1] || attack[2]);
                mixer::Headphones::Bus aux;
                std::memcpy(aux, g_bus[kAuxA], sizeof(aux));
                std::memset(g_bus, 0, sizeof(g_bus));
                EnhancedOcclusion(&v, 1, true);
                MixVoice(muffled, 0, false);
                assert(!std::memcmp(&control, &muffled, sizeof(control)));
                assert(!std::memcmp(aux, g_bus[kAuxA], sizeof(aux)));
                // At the attack the one-pole filter passes 1/4 of the input at 40% gain.
                for (int c = 0; c < 3; ++c)
                    assert(std::abs(g_bus[kMain][c][0] * 10 - attack[c]) < 10);
                EnhancedOcclusion(&v, 2, false);
                std::memset(g_bus, 0, sizeof(g_bus));
                MixVoice(v.pb, 0, true);
                assert(!std::memcmp(&control, &v.pb, sizeof(control)));
                assert(!std::memcmp(aux, g_bus[kAuxA], sizeof(aux)));
                g_headphones.finish(g_bus[kMain]);
            } else {
                MixVoice(v.pb, 0, false);
            }
            mixer::downmix(g_bus[kMain][0], g_bus[kMain][1], g_bus[kMain][2], kFrameSamples);
            s16 frames[kFrameSamples][2];
            g_limiter.Reset();
            g_limiter.Process(g_bus[kMain][0], g_bus[kMain][1], frames, kFrameSamples);
            if (channels == 4) {
                double energy[2]{};
                int peak[2]{};
                for (int j = 0; j < kFrameSamples; ++j) {
                    for (int c = 0; c < 2; ++c) {
                        double x = frames[j][c];
                        energy[c] += x*x;
                        if (std::abs(x) > std::abs(frames[peak[c]][c])) peak[c] = j;
                    }
                }
                printf("4 %d %.0f %.0f %d %d", i, energy[0], energy[1], peak[0], peak[1]);
                for (auto& f : frames) printf(" %d %d", f[0], f[1]);
                puts("");
            } else printf("%d %d %d %d\n", channels, i, frames[47][0], frames[47][1]);
        }
    }
    assert(EnhancedSpatialAudio(false) && !g_headphones.begin());
}
"""


def sweep(root: Path) -> str:
    src = root / "src"
    platform = src / "platform"
    game = src / "FrontlineDecompiled"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        d = Path(tmp)
        (d / "pan.cpp").write_text(GAME)
        (d / "test.cpp").write_text("#include <initializer_list>\n" + HOST)
        shared: list[str | Path] = ["clang++", "-O3", "-DFRONTLINE_NATIVE=1", "-idirafter", game / "include"]
        subprocess.run(shared + ["-DBUILD_VERSION=0", "-DVERSION_GMFE69", "-Wno-everything",
                       "-include", platform / "include/msl_compat.h", "-idirafter", root / "local/include",
                       "-I", game / "src/ea/snd", "-c", d / "pan.cpp", "-o", d / "pan.o"], check=True)
        subprocess.run(shared + ["-std=c++20", "-I", platform / "include", "-I", platform / "src",
                       d / "test.cpp", platform / "src/audio_limiter.cpp", d / "pan.o",
                       "-framework", "AudioToolbox", "-Wl,-dead_strip", "-o", d / "test"], check=True)
        return subprocess.check_output([d / "test"], text=True)


def correlation(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    return sum(x*y for x, y in zip(a, b, strict=True)) / math.sqrt(sum(x*x for x in a) * sum(y*y for y in b))


def check(root: Path) -> None:
    rows = {}
    for row in sweep(root).splitlines():
        mode, angle, *values = map(int, row.split())
        rows[mode, angle] = tuple(values)
    for mode in (2, 3):
        front, right, back, left = (rows[mode, i] for i in (0, 64, 128, 192))
        print(mode, "speakers, L/R peaks for front, right, back, left:", front, right, back, left)
        assert right == left[::-1] and right[1] > 15000 and right[0] == 0
        assert front[0] == front[1] > 0 and back[0] == back[1] > 0
        for i in range(256):
            assert rows[mode, i] == rows[mode, -i % 256][::-1]
        if mode == 2:
            assert all(rows[mode, i] == rows[mode, (128-i) % 256] for i in range(256))

    for i in range(256):
        l, r, *_ = rows[4, i]
        assert min(l, r) > 0 and max(l, r) < 16000**2 * 6
    for i in (0, 64, 128, 192):
        l, r, pl, pr, *_ = rows[4, i]
        print(f"{i * 360 / 256:g} degrees, R/L {10 * math.log10(r/l):.2f} dB, L-R delay {pl-pr} samples")
    l, r, pl, pr, *_ = rows[4, 64]
    assert r > 2*l and pl > pr
    l, r, pl, pr, *_ = rows[4, 192]
    assert l > 2*r and pr > pl
    front, rear = (rows[4, i][4:] for i in (0, 128))
    front_rear = correlation(front, rear)
    print(f"Front/rear correlation {front_rear:.3f}")
    assert abs(front_rear) < 0.95

    # Original stereo cannot distinguish a reflection across the ear axis.
    assert all(rows[5, i] == rows[5, (128-i) % 256] for i in range(256))
    assert rows[5, 64][0] == rows[5, 192][1] == 0
    assert rows[5, 64][1] == rows[5, 192][0] > 0
    a, b = rows[6, 0], rows[6, 128]
    corr = correlation(a, b)
    assert abs(corr) < 0.95
    errors, correlations = [], []
    for i in range(256):
        channels = [rows[6, i][c::2] for c in (0, 1)]
        energy_l, energy_r = (sum(x*x for x in samples) for samples in channels)
        pl, pr = (max(range(160), key=lambda j: abs(samples[j])) for samples in channels)
        l, r, axl, axr, *ax = rows[4, i]
        errors.append(abs(10 * math.log10((energy_r / energy_l) / (r / l))))
        # A one-count rounding difference can swap tied peaks. Check each
        # full ear response at zero lag and verify side delays separately.
        for c, samples in enumerate(channels):
            ref = ax[c::2]
            correlations.append(correlation(tuple(ref), samples))
        if i in (64, 192):
            assert pl - pr == axl - axr
            print(f"Software {i * 360 / 256:g}°, R/L {10 * math.log10(energy_r/energy_l):.2f} dB, L-R {pl-pr} samples")
    print(f"Software front/rear correlation 1.000 -> {corr:.3f}, max AX difference "
          f"{max(errors):.4f} dB, minimum ear correlation {min(correlations):.7f}")
    assert max(errors) < 0.1 and min(correlations) > 0.9999


if __name__ == "__main__":
    check(ROOT)
