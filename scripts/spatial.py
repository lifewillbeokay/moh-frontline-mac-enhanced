"""Keep the EA driver in charge of voices and pass directions to the host."""

from dialogue import integrate_dialogue
from elevation import integrate_elevation
from sources import Sources


def integrate_spatial(files: Sources) -> None:
    weapon = "FrontlineDecompiled/src/game/weapon.cpp"
    files.before(weapon, "void CWeapon::FireBullet() {", 'extern "C" bool EnhancedSpatialActive();\nextern "C" bool EnhancedMissionEnabled();\n')
    # Event 1 uses slot 3 for the report. The original projectile path
    # leaves it centered. Supplying the range as well can silence the gun.
    files.edit(weapon, "            sound[6] = SoundDistance(pos);\n        }",
                """            sound[6] = SoundDistance(pos);
        } else if (EnhancedMissionEnabled() && !g_bInMultiplayerMode &&
                   m_pHolder->AsSoldierObject() && g_Shell.GetSoundModeValue() != SOUNDMODE_MONO) {
            if (auto* listener = g_scene.GetPlayer(0)) {
                const u16 bearing = GetAzimuth(m_aimOrigin, listener);
                // Zero angle and zero distance mean unpositioned in the driver.
                if (EnhancedSpatialActive()) sound[3] = bearing ? bearing : 1;
            }
        }""")
    driver = "FrontlineDecompiled/src/ea/snd/snddrv.c"
    audio = "platform/src/audio.cpp"
    files.install("platform/src/", "Spatial.hpp")
    files.edit(driver, "void SNDPLATFORM_set3dpos(int voice) {\n    CHANPUB* v = chanpub(voice);",
                """extern "C" void EnhancedDirection(AXVPB*, u16, bool);
void SNDPLATFORM_set3dpos(int voice) {
    CHANPUB* v = chanpub(voice);
    if ((v->renderMode & 0x200) && v->channels == 1) {
        const bool placed = sndgs.opts.caps.speakers > 1 && v->bank >= 0 &&
                            (v->distance != 0 || v->azimuth != v->azimuthBase);
        EnhancedDirection(snddrv.voices[v->chanVoice[0]].axvpb, v->azimuth, placed);
    }""")
    files.after(audio, '#include "AudioTiming.hpp"', '\n#include "Spatial.hpp"')
    files.edit(audio, "AXVPB g_voices[AX_MAX_VOICES];", """AXVPB g_voices[AX_MAX_VOICES];
static_assert(kFrameSamples == mixer::Headphones::frames);
mixer::Headphones g_headphones;
static_assert(AX_MAX_VOICES <= mixer::Headphones::hardware);
struct OutputVoice {
    mixer::Direction direction;
    mixer::Muffle filter;
};
OutputVoice g_positions[AX_MAX_VOICES];
void ClearDirections() {
    std::fill_n(g_positions, AX_MAX_VOICES, OutputVoice{});
    g_headphones.reset();
}""")
    files.edit(audio, "void MixVoice(AXPB& pb) {", """void MixVoice(AXPB& pb, int index, bool positioned) {
    auto& direct = positioned ? g_headphones.direct() : g_bus[kMain];""")
    for index, channel in enumerate("LRS"):
        anchor = f"&pb.mix.vDelta{channel}, g_bus[kMain][{index}]"
        files.edit(audio, anchor, anchor.replace("g_bus[kMain]", "direct"))
    files.before(audio, "    for (Send& send : sends) {", """    s32 filtered[kFrameSamples];
    auto* dry = g_positions[index].filter.dry(out, filtered, kFrameSamples);
""")
    files.after(audio, "    for (Send& send : sends) {",
                "\n        const auto* samples = &send < sends + 3 ? dry : out;")
    files.edit(audio, "(out[i] * v) >> 15", "(samples[i] * v) >> 15")
    files.after(audio, "        *send.vol = (u16)v;\n    }",
                 '\n    if (positioned) g_headphones.add(index, g_positions[index].direction);')
    files.edit(audio, "    for (AXVPB& p : g_voices) {",
                """    const bool spatial = EnhancedMissionEnabled() && g_headphones.begin();
    int routed = 0;
    for (AXVPB& p : g_voices) {""")
    files.edit(audio, "            MixVoice(p.pb);", """            const auto& source = g_positions[p.index].direction;
            const bool positioned = spatial && (source.positioned || source.elevation != 0);
            MixVoice(p.pb, p.index, positioned);
            routed += positioned;""")
    files.after(audio, "    u32 voices, voicesMost;", '\n    int spatialPeak;')
    files.edit(audio, "    if (EnhancedMissionEnabled())\n        mixer::downmix(", """    if (spatial) {
        routed += g_headphones.finish(g_bus[kMain]);
        if (g_log.on) {
            g_log.spatialPeak = std::max(g_log.spatialPeak, routed);
            if (g_log.frames == 199) {
                std::fprintf(stderr, "[spatial] %d directional voices\\n", g_log.spatialPeak);
                g_log.spatialPeak = 0;
            }
        }
    }
    if (EnhancedMissionEnabled())
        mixer::downmix(""")
    files.edit(audio, "void AXInit(void) {", """bool EnhancedSpatialAudio(bool enabled) {
    return g_headphones.enable(enabled && EnhancedMissionEnabled());
}
bool EnhancedSpatialActive() { return g_headphones.enabled(); }
void EnhancedSoftwareMix(const mixer::SoftwareBlock* block, s32** aux) {
    g_headphones.software(*block, aux);
}
void EnhancedDirection(AXVPB* voice, u16 angle, bool placed) {
    if (voice && voice->index < AX_MAX_VOICES) {
        auto& direction = g_positions[voice->index].direction;
        direction.angle = angle;
        direction.positioned = placed;
        if (!placed) direction.elevation = 0;
    }
}
void EnhancedElevation(AXVPB* voice, s16 elevation) {
    if (voice && voice->index < AX_MAX_VOICES)
        g_positions[voice->index].direction.elevation = elevation;
}
void EnhancedOcclusion(AXVPB* voice, int handle, bool blocked) {
    if (voice && voice->index < AX_MAX_VOICES)
        g_positions[voice->index].filter.set(handle, blocked);
}

void AXInit(void) {
    ClearDirections();""")
    files.after(audio, "            g_voiceUsed[i] = true;", '\n            g_positions[i] = {};')
    files.after(audio, "void frontline::os::ResetAudio() {", '\n    ClearDirections();')
    # Directions follow the voices. The live Audio Unit stays outside snapshots.
    files.after(audio, "        decltype(g_voices) voices;", '\n        decltype(g_positions) positions;')
    files.after(audio, "        std::memcpy(m.voices, g_voices, sizeof(g_voices));",
                 '\n        std::memcpy(m.positions, g_positions, sizeof(g_positions));')
    files.edit(audio, "        std::memcpy(g_voices, m.voices, sizeof(g_voices));",
                """        std::memcpy(g_voices, m.voices, sizeof(g_voices));
        std::memcpy(g_positions, m.positions, sizeof(g_positions));
        g_headphones.reset();""")
    files.edit("apps/shared/Bridge/FrontlineBridge.h", "void EnhancedMission(bool enabled);",
                "void EnhancedMission(bool enabled);\nbool EnhancedSpatialAudio(bool enabled);\nbool EnhancedSpatialActive(void);")
    files.after("apps/headless/main.cpp", 'extern "C" void EnhancedMission(bool);',
                 '\nextern "C" bool EnhancedSpatialAudio(bool);')
    files.edit("apps/headless/main.cpp", 'std::getenv("FE_MISSION")) EnhancedMission(true);',
                """std::getenv("FE_MISSION")) {
        EnhancedMission(true);
        if (std::getenv("FE_SPATIAL") && !EnhancedSpatialAudio(true)) return 1;
    }""")
    integrate_elevation(files)
    integrate_dialogue(files)
