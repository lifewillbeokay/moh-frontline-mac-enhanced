"""Keep the EA driver in charge of voices and pass directions to the host."""

from dialogue import integrate_dialogue
from elevation import integrate_elevation


def integrate_spatial(edit, files, root):
    weapon = "FrontlineDecompiled/src/game/weapon.cpp"
    edit(weapon, "void CWeapon::FireBullet() {",
         'extern "C" bool EnhancedSpatialActive();\nvoid CWeapon::FireBullet() {')
    # Event 1 uses slot 3 for the report. The original projectile path
    # leaves it centered. Supplying the range as well can silence the gun.
    edit(
        weapon,
        "            sound[6] = SoundDistance(pos);\n        }",
        """            sound[6] = SoundDistance(pos);
        } else if (EnhancedSpatialActive() && !g_bInMultiplayerMode &&
                   m_pHolder->AsSoldierObject() && g_Shell.GetSoundModeValue() != SOUNDMODE_MONO) {
            if (auto* listener = g_scene.GetPlayer(0)) {
                const u16 bearing = GetAzimuth(m_aimOrigin, listener);
                // Zero angle and zero distance mean unpositioned in the driver.
                sound[3] = bearing ? bearing : 1;
            }
        }""",
    )
    driver = "FrontlineDecompiled/src/ea/snd/snddrv.c"
    audio = "platform/src/audio.cpp"
    files["platform/src/Spatial.hpp"] = (root / "apple/Spatial.hpp").read_text()
    edit(
        driver, "void SNDPLATFORM_set3dpos(int voice) {\n    CHANPUB* v = chanpub(voice);",
        """extern "C" void EnhancedDirection(AXVPB*, u16, bool);
void SNDPLATFORM_set3dpos(int voice) {
    CHANPUB* v = chanpub(voice);
    if ((v->renderMode & 0x200) && v->channels == 1) {
        const bool placed = sndgs.opts.caps.speakers > 1 && v->bank >= 0 &&
                            (v->distance != 0 || v->azimuth != v->azimuthBase);
        EnhancedDirection(snddrv.voices[v->chanVoice[0]].axvpb, v->azimuth, placed);
    }""",
    )
    edit(audio, '#include "AudioTiming.hpp"', '#include "AudioTiming.hpp"\n#include "Spatial.hpp"')
    edit(audio, "AXVPB g_voices[AX_MAX_VOICES];", """AXVPB g_voices[AX_MAX_VOICES];
static_assert(kFrameSamples == mixer::Headphones::frames);
mixer::Headphones g_headphones;
static_assert(AX_MAX_VOICES <= mixer::Headphones::hardware);
mixer::Direction g_positions[AX_MAX_VOICES];
void ClearDirections() {
    std::fill_n(g_positions, AX_MAX_VOICES, mixer::Direction{});
    g_headphones.reset();
}""")
    edit(audio, "void MixVoice(AXPB& pb) {", """void MixVoice(AXPB& pb, int index) {
    auto& direct = index >= 0 ? g_headphones.direct() : g_bus[kMain];""")
    for channel, index in zip("LRS", range(3)):
        anchor = f"&pb.mix.vDelta{channel}, g_bus[kMain][{index}]"
        edit(audio, anchor, anchor.replace("g_bus[kMain]", "direct"))
    edit(audio, "        *send.vol = (u16)v;\n    }", """        *send.vol = (u16)v;
    }
    if (index >= 0) g_headphones.add(index, g_positions[index]);""")
    edit(audio, "    for (AXVPB& p : g_voices) {", """    const bool spatial = EnhancedMissionEnabled() && g_headphones.begin();
    int routed = 0;
    for (AXVPB& p : g_voices) {""")
    edit(audio, "            MixVoice(p.pb);", """            auto& source = g_positions[p.index];
            if (spatial && (source.positioned || source.elevation != 0)) {
                MixVoice(p.pb, p.index);
                ++routed;
            } else {
                MixVoice(p.pb, -1);
            }""")
    edit(audio, "    u32 voices, voicesMost;", "    u32 voices, voicesMost;\n    int spatialPeak;")
    edit(audio, "    if (EnhancedMissionEnabled())\n        mixer::downmix(",
         """    if (spatial) {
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
    edit(audio, "void AXInit(void) {", """bool EnhancedSpatialAudio(bool enabled) {
    return g_headphones.enable(enabled && EnhancedMissionEnabled());
}
bool EnhancedSpatialActive() { return g_headphones.enabled(); }
void EnhancedSoftwareMix(const mixer::SoftwareBlock* block, s32** aux) {
    g_headphones.software(*block, aux);
}
void EnhancedDirection(AXVPB* voice, u16 angle, bool placed) {
    if (voice && voice->index < AX_MAX_VOICES) {
        auto& direction = g_positions[voice->index];
        direction.angle = angle;
        direction.positioned = placed;
        if (!placed) direction.elevation = 0;
    }
}
void EnhancedElevation(AXVPB* voice, s16 elevation) {
    if (voice && voice->index < AX_MAX_VOICES)
        g_positions[voice->index].elevation = elevation;
}

void AXInit(void) {
    ClearDirections();""")
    edit(audio, "            g_voiceUsed[i] = true;",
         "            g_voiceUsed[i] = true;\n            g_positions[i] = {};")
    edit(audio, "void frontline::os::ResetAudio() {",
         "void frontline::os::ResetAudio() {\n    ClearDirections();")
    # Directions follow the voices. The live Audio Unit stays outside snapshots.
    edit(audio, "        decltype(g_voices) voices;",
         "        decltype(g_voices) voices;\n        decltype(g_positions) positions;")
    edit(audio, "        std::memcpy(m.voices, g_voices, sizeof(g_voices));",
         """        std::memcpy(m.voices, g_voices, sizeof(g_voices));
        std::memcpy(m.positions, g_positions, sizeof(g_positions));""")
    edit(audio, "        std::memcpy(g_voices, m.voices, sizeof(g_voices));",
         """        std::memcpy(g_voices, m.voices, sizeof(g_voices));
        std::memcpy(g_positions, m.positions, sizeof(g_positions));
        g_headphones.reset();""")
    edit("apps/shared/Bridge/FrontlineBridge.h", "void EnhancedMission(bool enabled);",
         "void EnhancedMission(bool enabled);\nbool EnhancedSpatialAudio(bool enabled);\nbool EnhancedSpatialActive(void);")
    edit("apps/headless/main.cpp", 'extern "C" void EnhancedMission(bool);',
         'extern "C" void EnhancedMission(bool);\nextern "C" bool EnhancedSpatialAudio(bool);')
    edit("apps/headless/main.cpp", 'std::getenv("FE_MISSION")) EnhancedMission(true);',
         """std::getenv("FE_MISSION")) {
        EnhancedMission(true);
        if (std::getenv("FE_SPATIAL") && !EnhancedSpatialAudio(true)) return 1;
    }""")
    integrate_elevation(edit)
    integrate_dialogue(edit, files, root)
