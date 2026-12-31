"""Carry elevation from world events to their own mono AX voices."""


def integrate_elevation(edit):
    root = "FrontlineDecompiled/"
    game = root + "src/game/"
    snd = root + "src/ea/snd/"
    sound = game + "sound.cpp"
    interface = root + "include/game/sound.h"
    aems = snd + "saems.c"
    bank = root + "include/ea/snd/aems.h"

    # Listener height follows the actual camera, including crouch. Looking
    # through a scope shouldn't tilt the acoustic horizon with the rifle.
    edit(interface, "int AEMS_UpdateEvent(void*, int);", """s16 SoundElevation(const CVector3& source);
int AEMS_UpdateEvent(void*, int, s16 elevation = 0);""")
    edit(interface, "int AEMS_SendEvent(void*);", "int AEMS_SendEvent(void*, s16 elevation = 0);")
    edit(sound, "static inline int SendEvent(int* event) {", """#include "ea/snd/SoftwareBlock.hpp"
extern "C" bool EnhancedSpatialActive();
int BeginAtElevation(void*, s16);
int UpdateAtElevation(int, void*, s16);

s16 SoundElevation(const CVector3& source) {
    if (!EnhancedSpatialActive() || g_bInMultiplayerMode ||
        g_Shell.GetSoundModeValue() == SOUNDMODE_MONO) return 0;
    const auto* player = g_scene.GetPlayer(0);
    if (!player) return 0;
    const float* ear = player->m_camera.m_localToWorld.m[3];
    const float x = source.x - ear[0], y = source.y - ear[1], z = source.z - ear[2];
    const float horizontal = sqrtf(x*x + y*y);
    if (!isfinite(horizontal) || !isfinite(z) || (horizontal < 0.01f && fabsf(z) < 0.01f))
        return 0;
    s16 angle = (s16)roundf(atan2f(z, horizontal) * 5729.57795f);
    return angle ? angle : mixer::levelSource;
}

static inline int SendEvent(int* event, s16 elevation = 0) {""")
    edit(sound, "int handle = SNDAEMS_beginevent(event);",
         "int handle = elevation ? BeginAtElevation(event, elevation) : SNDAEMS_beginevent(event);")
    edit(sound, "int AEMS_UpdateEvent(void* event, int handle) {",
         "int AEMS_UpdateEvent(void* event, int handle, s16 elevation) {")
    edit(sound, "int result = SNDAEMS_updateevent(handle, event);",
         "int result = elevation ? UpdateAtElevation(handle, event, elevation) : SNDAEMS_updateevent(handle, event);")
    edit(sound, "int AEMS_SendEvent(void* event) {\n    return SendEvent((int*)event);",
         "int AEMS_SendEvent(void* event, s16 elevation) {\n    return SendEvent((int*)event, elevation);")

    # Preserve every game event word, especially distance (also used for gain).
    weapon = game + "weapon.cpp"
    edit(weapon, "    int sound[8];", "    s16 elevation = 0;\n    int sound[8];")
    edit(weapon, "            sound[3] = (u16)GetAzimuth(pos, listener);",
         "            elevation = SoundElevation(pos);\n            sound[3] = (u16)GetAzimuth(pos, listener);")
    edit(weapon, "                const u16 bearing = GetAzimuth(m_aimOrigin, listener);",
         """                elevation = SoundElevation(m_aimOrigin);
                const u16 bearing = GetAzimuth(m_aimOrigin, listener);""")
    edit(weapon, "        AEMS_SendEvent(&stop);\n        AEMS_SendEvent(sound);",
         "        AEMS_SendEvent(&stop);\n        AEMS_SendEvent(sound, elevation);")
    edit(game + "thrownbullet.cpp", "    AEMS_SendEvent(sound);",
         "    AEMS_SendEvent(sound, SoundElevation(pos));")
    edit(game + "impact.cpp", "        AEMS_BeginEvent(sound);",
         "        AEMS_SendEvent(sound, SoundElevation(m_hitPos));")
    edit(sound, "    int handle = SendEvent(event);",
         "    int handle = SendEvent(event, parms.m_positional && node != g_scene.GetPlayer(0) ? SoundElevation(pos) : 0);")
    for anchor, height in (
        ("event[2] = (int)(256.0f * distance);", "SoundElevation(pos)"),
        ("    event[2] = (int)(0.5f + 256.0f * distance);\n    }", "local ? 0 : SoundElevation(pos)"),
        ("event[3] = distance;", "elevation"),
        ("event[6] = 1;", "SoundElevation(pos)"),
    ):
        edit(sound, anchor + "\n    SendEvent(event);", anchor + f"\n    SendEvent(event, {height});")
    edit(sound, "void PlayReloadSound(long sound, CAnimObject* obj) {",
         "void PlayReloadSound(long sound, CAnimObject* obj) {\n    s16 elevation = 0;")
    edit(sound, "        obj->GetPosition(pos);\n        azimuth = GetAzimuth(pos, player);",
         """        obj->GetPosition(pos);
        elevation = SoundElevation(pos);
        azimuth = GetAzimuth(pos, player);""")
    # The whiz event uses an extrapolated endpoint. Use the closest point
    # on the flight line for height instead of the far end of the sweep.
    edit(sound, "    event[3] = (int)distance;\n    return SendEvent(event);", """    event[3] = (int)distance;
    const CVector3 nearest(from.x + 0.5f * along * dir.x, from.y + 0.5f * along * dir.y,
                           from.z + 0.5f * along * dir.z);
    return SendEvent(event, SoundElevation(nearest));""")

    script = game + "bsbifunc.cpp"
    edit(script, "void BIFunc_AEMSEvent(int** sp, void* self) {",
         'extern "C" bool EnhancedSpatialActive();\nvoid BIFunc_AEMSEvent(int** sp, void* self) {')
    edit(script, "    switch (mode) {\n    case 0:\n        handle = AEMS_SendEvent(data);", """    s16 elevation = 0;
    if (positional && mode >= 0 && mode <= 2 && EnhancedSpatialActive() && !g_bInMultiplayerMode) {
        CVector3 source;
        if (self) ((ISceneNode*)self)->GetPosition(source);
        else source = pos;
        if (self != g_scene.GetPlayer(0)) elevation = SoundElevation(source);
    }
    switch (mode) {
    case 0:
        handle = AEMS_SendEvent(data, elevation);""")
    edit(script, "        handle = AEMS_BeginEvent(data);", "        handle = AEMS_SendEvent(data, elevation);")
    edit(script, "        handle = AEMS_UpdateEvent(data, eventHandle);",
         "        handle = AEMS_UpdateEvent(data, eventHandle, elevation);")
    schedule = game + "soundschedule.cpp"
    edit(schedule, "    /* 0x8C */ SoundScheduleRegistrationRecord* m_next;",
         "    s16 elevation; // in native padding, refreshed with the azimuth\n    /* 0x8C */ SoundScheduleRegistrationRecord* m_next;")
    for anchor, pos in (("rec->m_data[rec->m_azimuthIndex] = azimuth;", "pos"),
                        ("rec->m_data[rec->m_azimuthIndex] = GetAzimuth(rec->m_position, Listener(rec->m_position));", "rec->m_position")):
        exclude = "rec->m_node == g_scene.GetPlayer(0) ? 0 : " if pos == "pos" else ""
        edit(schedule, anchor, anchor + f"\n            rec->elevation = {exclude}SoundElevation({pos});")
    edit(schedule, "AEMS_UpdateEvent(rec->m_data, rec->m_handle)",
         "AEMS_UpdateEvent(rec->m_data, rec->m_handle, rec->elevation)")

    # Store height in existing padding, so delayed starts and overlapping
    # events keep independent heights. Both structures have file size asserts.
    edit(bank, "    /* 0x04 */ u8 dirty;  // update on the next pass",
         "    /* 0x04 */ u8 dirty;  // update on the next pass\n    /* 0x06 */ s16 elevation;")
    edit(bank, "    /* 0x40 */ u16 dry;", "    /* 0x40 */ u16 dry;\n    /* 0x42 */ s16 elevation;")
    signature = "int SNDAEMSI_stuffparam(int value, int event, int param, int handle"
    edit(bank, signature + ");", signature + ", s16 elevation = 0);")
    edit(aems, signature + ") {", signature + ", s16 elevation) {")
    for name, args, call, comparison in (
        ("begin", "void* data", "data", "=="),
        ("update", "int handle, void* data", "handle, data", ">="),
    ):
        anchor = f"int SNDAEMSI_{name}event({args}) {{"
        elevated = name.title() + "AtElevation"
        edit(aems, anchor, f"""int {elevated}({args}, s16 elevation);
{anchor}
    return {elevated}({call}, 0);
}}

int {elevated}({args}, s16 elevation) {{""")
        anchor = f"if (SNDAEMSI_stuffparam(*params, num, i, handle) {comparison} 0)"
        edit(aems, anchor, anchor.replace("handle)", "handle, elevation)"))
    anchor = "                    if (inst != NULL && inst->handle == handle) {\n                        result = 0;\n                        AEMS_compdyn(module, inst, p->compIndex)->out = value;"
    edit(aems, anchor, anchor + "\n                        inst->elevation = elevation;")
    anchor = "            aemscompinfo[d->comp->type].update(d, module);"
    edit(aems, anchor, """            if (d->comp->type == AEMSCOMP_PLAYER)
                ((AEMSCOMPDYNAMICPLAYER*)d)->elevation = inst->elevation;
""" + anchor)
    edit(snd + "saemsbnk.c", "        voice = &sndgs.voices[v];", """        voice = &sndgs.voices[v];
        extern void BankElevation(int, s16);
        BankElevation(v, d->elevation);""")
    edit(snd + "snddrv.c", 'extern "C" void EnhancedDirection(AXVPB*, u16, bool);', """extern "C" void EnhancedElevation(AXVPB*, s16);
void BankElevation(int voice, s16 elevation) {
    CHANPUB* v = chanpub(voice);
    if (sndgs.opts.caps.speakers == 1 || v->bank < 0) elevation = 0;
    if ((v->renderMode & 0x200) && v->channels == 1)
        EnhancedElevation(snddrv.voices[v->chanVoice[0]].axvpb, elevation);
}
extern "C" void EnhancedDirection(AXVPB*, u16, bool);""")
