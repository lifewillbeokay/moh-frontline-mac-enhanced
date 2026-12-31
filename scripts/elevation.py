"""Carry world positions through the sound bank without changing event data."""


def integrate_elevation(edit):
    root = "FrontlineDecompiled/"
    game = root + "src/game/"
    snd = root + "src/ea/snd/"
    sound = game + "sound.cpp"
    interface = root + "include/game/sound.h"
    aems = snd + "saems.c"
    bank = root + "include/ea/snd/aems.h"

    # A copy of the position follows the event. Never keep a scene node
    # in the audio worker, even when the game schedules repeated updates.
    for header, anchor in ((interface, '#include "game/soundtable.h"'), (bank, '#include "ea/snd/sndi.h"')):
        edit(header, anchor, anchor + '\n#include "ea/snd/CameraAudio.hpp"')
    edit(interface, "int AEMS_UpdateEvent(void*, int);", """mixer::Origin SoundOrigin(const CVector3& source);
int AEMS_UpdateEvent(void*, int, mixer::Origin origin = {});""")
    edit(interface, "int AEMS_SendEvent(void*);", "int AEMS_SendEvent(void*, mixer::Origin origin = {});")
    edit(sound, "static inline int SendEvent(int* event) {", """#include "ea/snd/SoftwareBlock.hpp"
extern "C" bool EnhancedSpatialActive();
int BeginAtPosition(void*, mixer::Origin);
int UpdateAtPosition(int, void*, mixer::Origin);

mixer::Origin SoundOrigin(const CVector3& source) {
    if (!EnhancedSpatialActive() || g_bInMultiplayerMode ||
        g_Shell.GetSoundModeValue() == SOUNDMODE_MONO) return {};
    const auto* player = g_scene.GetPlayer(0);
    if (!player) return {};
    const float* ear = player->m_camera.m_localToWorld.m[3];
    const float x = source.x - ear[0], y = source.y - ear[1], z = source.z - ear[2];
    const float horizontal = sqrtf(x*x + y*y);
    if (!isfinite(horizontal) || !isfinite(z) || (horizontal < 0.01f && fabsf(z) < 0.01f))
        return {};
    s16 angle = (s16)roundf(atan2f(z, horizontal) * 5729.57795f);
    return {source.x, source.y, source.z, angle ? angle : mixer::levelSource};
}

static inline int SendEvent(int* event, mixer::Origin origin = {}) {""")
    edit(sound, "int handle = SNDAEMS_beginevent(event);",
         "int handle = origin.elevation ? BeginAtPosition(event, origin) : SNDAEMS_beginevent(event);")
    edit(sound, "int AEMS_UpdateEvent(void* event, int handle) {",
         "int AEMS_UpdateEvent(void* event, int handle, mixer::Origin origin) {")
    edit(sound, "int result = SNDAEMS_updateevent(handle, event);",
         "int result = origin.elevation ? UpdateAtPosition(handle, event, origin) : SNDAEMS_updateevent(handle, event);")
    edit(sound, "int AEMS_SendEvent(void* event) {\n    return SendEvent((int*)event);",
         "int AEMS_SendEvent(void* event, mixer::Origin origin) {\n    return SendEvent((int*)event, origin);")

    # Preserve every game event word, especially distance (also used for gain).
    weapon = game + "weapon.cpp"
    edit(weapon, "    int sound[8];", "    mixer::Origin origin{};\n    int sound[8];")
    edit(weapon, "            sound[3] = (u16)GetAzimuth(pos, listener);",
         "            origin = SoundOrigin(pos);\n            sound[3] = (u16)GetAzimuth(pos, listener);")
    edit(weapon, "                const u16 bearing = GetAzimuth(m_aimOrigin, listener);",
         """                origin = SoundOrigin(m_aimOrigin);
                const u16 bearing = GetAzimuth(m_aimOrigin, listener);""")
    edit(weapon, "        AEMS_SendEvent(&stop);\n        AEMS_SendEvent(sound);",
         "        AEMS_SendEvent(&stop);\n        AEMS_SendEvent(sound, origin);")
    edit(game + "thrownbullet.cpp", "    AEMS_SendEvent(sound);",
         "    AEMS_SendEvent(sound, SoundOrigin(pos));")
    edit(game + "impact.cpp", "        AEMS_BeginEvent(sound);",
         "        AEMS_SendEvent(sound, SoundOrigin(m_hitPos));")
    edit(sound, "    int handle = SendEvent(event);",
         "    int handle = SendEvent(event, parms.m_positional && node != g_scene.GetPlayer(0) ? SoundOrigin(pos) : mixer::Origin{});")
    for anchor, height in (
        ("event[2] = (int)(256.0f * distance);", "SoundOrigin(pos)"),
        ("    event[2] = (int)(0.5f + 256.0f * distance);\n    }", "local ? mixer::Origin{} : SoundOrigin(pos)"),
        ("event[3] = distance;", "origin"),
        ("event[6] = 1;", "SoundOrigin(pos)"),
    ):
        edit(sound, anchor + "\n    SendEvent(event);", anchor + f"\n    SendEvent(event, {height});")
    edit(sound, "void PlayReloadSound(long sound, CAnimObject* obj) {",
         "void PlayReloadSound(long sound, CAnimObject* obj) {\n    mixer::Origin origin{};")
    edit(sound, "        obj->GetPosition(pos);\n        azimuth = GetAzimuth(pos, player);",
         """        obj->GetPosition(pos);
        origin = SoundOrigin(pos);
        azimuth = GetAzimuth(pos, player);""")
    # The whiz event uses an extrapolated endpoint. Use the closest point
    # on the flight line for height instead of the far end of the sweep.
    edit(sound, "    event[3] = (int)distance;\n    return SendEvent(event);", """    event[3] = (int)distance;
    const CVector3 nearest(from.x + 0.5f * along * dir.x, from.y + 0.5f * along * dir.y,
                           from.z + 0.5f * along * dir.z);
    return SendEvent(event, SoundOrigin(nearest));""")

    script = game + "bsbifunc.cpp"
    edit(script, "void BIFunc_AEMSEvent(int** sp, void* self) {",
         'extern "C" bool EnhancedSpatialActive();\nvoid BIFunc_AEMSEvent(int** sp, void* self) {')
    edit(script, "    switch (mode) {\n    case 0:\n        handle = AEMS_SendEvent(data);", """    mixer::Origin origin{};
    if (positional && mode >= 0 && mode <= 2 && EnhancedSpatialActive() && !g_bInMultiplayerMode) {
        CVector3 source;
        if (self) ((ISceneNode*)self)->GetPosition(source);
        else source = pos;
        if (self != g_scene.GetPlayer(0)) origin = SoundOrigin(source);
    }
    switch (mode) {
    case 0:
        handle = AEMS_SendEvent(data, origin);""")
    edit(script, "        handle = AEMS_BeginEvent(data);", "        handle = AEMS_SendEvent(data, origin);")
    edit(script, "        handle = AEMS_UpdateEvent(data, eventHandle);",
         "        handle = AEMS_UpdateEvent(data, eventHandle, origin);")
    schedule = game + "soundschedule.cpp"
    edit(schedule, "    /* 0x8C */ SoundScheduleRegistrationRecord* m_next;",
         "    s16 elevation; // in native padding, refreshed with the azimuth\n"
         "    mixer::Origin origin() const { return {m_position.x, m_position.y, m_position.z, elevation}; }\n"
         "    /* 0x8C */ SoundScheduleRegistrationRecord* m_next;")
    for anchor, pos in (("rec->m_data[rec->m_azimuthIndex] = azimuth;", "pos"),
                        ("rec->m_data[rec->m_azimuthIndex] = GetAzimuth(rec->m_position, Listener(rec->m_position));", "rec->m_position")):
        exclude = "rec->m_node == g_scene.GetPlayer(0) ? 0 : " if pos == "pos" else ""
        extra = "\n            rec->m_position = pos;" if pos == "pos" else ""
        edit(schedule, anchor, anchor + extra + f"\n            rec->elevation = {exclude}SoundOrigin({pos}).elevation;")
    edit(schedule, "AEMS_UpdateEvent(rec->m_data, rec->m_handle)",
         "AEMS_UpdateEvent(rec->m_data, rec->m_handle, rec->origin())")

    # Preserve both bank layouts. The instance owns the index, and the
    # player borrows it only while the bank runs that component.
    edit(bank, "    /* 0x04 */ u8 dirty;  // update on the next pass",
         "    /* 0x04 */ u8 dirty;  // update on the next pass\n    /* 0x06 */ u16 originIndex;")
    edit(bank, "    /* 0x40 */ u16 dry;", "    /* 0x40 */ u16 dry;\n    /* 0x42 */ u16 originIndex;")
    signature = "int SNDAEMSI_stuffparam(int value, int event, int param, int handle"
    edit(bank, signature + ");", signature + ", mixer::Origin origin = {});")
    edit(aems, signature + ") {", signature + ", mixer::Origin origin) {")
    for name, args, call, comparison in (
        ("begin", "void* data", "data", "=="),
        ("update", "int handle, void* data", "handle, data", ">="),
    ):
        anchor = f"int SNDAEMSI_{name}event({args}) {{"
        elevated = name.title() + "AtPosition"
        edit(aems, anchor, f"""int {elevated}({args}, mixer::Origin origin);
{anchor}
    return {elevated}({call}, {{}});
}}

int {elevated}({args}, mixer::Origin origin) {{""")
        anchor = f"if (SNDAEMSI_stuffparam(*params, num, i, handle) {comparison} 0)"
        edit(aems, anchor, anchor.replace("handle)", "handle, origin)"))
    anchor = "                    if (inst != NULL && inst->handle == handle) {\n                        result = 0;\n                        AEMS_compdyn(module, inst, p->compIndex)->out = value;"
    edit(aems, anchor, anchor + """
                        inst->originIndex = mixer::worldAudio.store(inst->originIndex, handle, origin);""")
    edit(aems, "    SNDMEMI_free(inst->exec);", """    mixer::worldAudio.release(inst->originIndex, handle);
    SNDMEMI_free(inst->exec);""")
    anchor = "            aemscompinfo[d->comp->type].update(d, module);"
    edit(aems, anchor, """            if (d->comp->type == AEMSCOMP_PLAYER)
                ((AEMSCOMPDYNAMICPLAYER*)d)->originIndex =
                    mixer::worldAudio.find(inst->originIndex, inst->handle) ? inst->originIndex : 0;
""" + anchor)
    anchor = "        if (d->in[5] != d->fx) {"
    edit(snd + "saemsbnk.c", anchor, """        extern void BankPosition(int, u16);
        BankPosition(v, d->originIndex);
""" + anchor)
    edit(sound, "void SoundSync() {\n    AEMS_Update();", """void SoundSync() {
    AEMS_Update();
    if ((g_uiGameState & GAMESTATE_IN_LEVEL) && EnhancedSpatialActive() && !g_bInMultiplayerMode) {
        if (const auto* listener = g_scene.GetPlayer(0)) {
            extern void UpdateSoundCamera(const float camera[4][4]);
            SNDSYS_entercritical();
            UpdateSoundCamera(listener->m_camera.m_localToWorld.m);
            SNDSYS_leavecritical();
        }
    }""")
    anchor = "    gAEMSAmbientTrackEvent[4] = distance;\n    SNDSYS_entercritical();\n"
    edit(sound, anchor + "    int result = SNDAEMS_updateevent(g_hAEMSAmbientTrack, gAEMSAmbientTrackEvent);", anchor +
         """    auto origin = g_ambientSourceOnPlayer ? mixer::Origin{} : SoundOrigin(g_ambientSourcePos);
    int result = origin.elevation ? UpdateAtPosition(g_hAEMSAmbientTrack, gAEMSAmbientTrackEvent, origin)
                                  : SNDAEMS_updateevent(g_hAEMSAmbientTrack, gAEMSAmbientTrackEvent);""")
