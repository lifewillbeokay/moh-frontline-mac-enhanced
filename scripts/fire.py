"""Fade fixed-position fire loops without moving the game's triggers."""


def integrate_fire(edit, files, root):
    game = "FrontlineDecompiled/src/game/"
    headers = "FrontlineDecompiled/include/game/"
    sound = game + "sound.cpp"
    schedule = game + "soundschedule.cpp"
    files[game + "FireFade.hpp"] = (root / "apple/FireFade.hpp").read_text()

    # Generic loops also play machinery. Check the table key and script
    # together. Exclude one-shots, attached voices and completion callbacks.
    script = game + "bsbifunc.cpp"
    edit(script, '#include "game/soundschedule.h"',
         '#include "game/soundschedule.h"\nextern "C" bool EnhancedMissionEnabled();')
    edit(script, "        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script);",
         """        const bool fire = bank == 446 && sound == 57 && !self && flags == -1 &&
            parms.m_positional && parms.m_scheduled && !parms.m_looped && parms.m_volume > 0 &&
            script && script->m_class && !g_bInMultiplayerMode && EnhancedMissionEnabled() &&
            (!strcmp(script->m_class->m_name, "PlaySoundLoop_1_3_Fire") ||
             !strcmp(script->m_class->m_name, "PlayFireLoopParent") ||
             !strcmp(script->m_class->m_name, "PlaySoundLoop"));
        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script, fire);""")
    edit(headers + "sound.h", "const CSoundTable::SSoundParms&, int, BSObject*);",
         "const CSoundTable::SSoundParms&, int, BSObject*, bool fire = false);")
    edit(sound, "                      BSObject* script) {",
         "                      BSObject* script, bool fire) {")
    # Preserve both game RNG draws even when reusing a fading voice.
    edit(sound, "    event[9] = parms.m_volume;", """    event[9] = parms.m_volume;
    if (fire) {
        const int resumed = g_SoundSchedule.ResumeFire(script);
        if (resumed >= 0) return resumed;
        event[9] = 0;
    }""")
    edit(sound, "    if (parms.m_scheduled) {",
         "    if (fire && handle < 0) return handle;\n    if (parms.m_scheduled) {")
    edit(sound, "rangeScale, event[1] == 1, parms.m_looped);",
         "rangeScale, event[1] == 1, parms.m_looped, fire ? parms.m_volume : 0);")

    # Use the level's own cylinder dimensions, read once while the owner is
    # alive. Never write the shape or expand the gameplay proximity masks.
    edit(game + "proxtrig.cpp", "static int g_PopUpMsgTimer;", """#include "FireFade.hpp"
static int g_PopUpMsgTimer;""")
    edit(game + "proxtrig.cpp", "static inline bool IsLadder(const TriggerData* data) {",
         """void SetFireBounds(FireFade& fire, const TriggerObject_struct* trigger) {
    if (!trigger || !trigger->m_data) return;
    const auto* data = Data(trigger);
    if (data->m_shape != TRIGGER_CYLINDER || !data->m_playerLeave ||
        data->m_playerLeave[0] != 1 || data->m_playerLeave[1] != 67) return;
    fire.radius = Fixed(data->m_size0);
    fire.top = Fixed(data->m_size1);
    fire.bottom = Fixed(data->m_size2);
}

static inline bool IsLadder(const TriggerData* data) {""")
    edit(headers + "soundschedule.h", "EBSEventEnum, float, bool, int);",
         "EBSEventEnum, float, bool, int, int fireVolume = 0);\n    int ResumeFire(BSObject*);")
    edit(schedule, "#define SOUND_SCHEDULE_SIZE 100",
         '#include "FireFade.hpp"\n#define SOUND_SCHEDULE_SIZE 100')
    edit(schedule, "    SoundScheduleRegistrationRecord() {}",
         "    SoundScheduleRegistrationRecord() {}\n    FireFade fire;")
    edit(schedule, "void SoundSchedule::Update(int frames) {", """int SoundSchedule::ResumeFire(BSObject* owner) {
    for (auto* rec = m_head; rec; rec = rec->m_next) {
        if (rec->fire.leaving && rec->m_object == owner && rec->fire.ownerID == owner->m_uniqueID) {
            rec->fire.leaving = false;
            return rec->m_handle;
        }
    }
    return -1;
}

void SoundSchedule::Update(int frames) {""")
    edit(schedule, "bool tracked, int delay) {", """bool tracked, int delay, int fireVolume) {
    // A release must give its scheduler slot back under pressure.
    if (!g_FreeRecordList) {
        for (auto* r = m_head; r; r = r->m_next) {
            if (!r->fire.leaving) continue;
            r->fire = {};
            RemoveSound(r->m_handle, true);
            break;
        }
        if (fireVolume && !g_FreeRecordList) {
            AEMS_EndEvent(data, handle);
            return;
        }
    }""")
    edit(schedule, "    rec->m_type = type;", """    rec->fire = {};
    if (fireVolume) {
        extern void SetFireBounds(FireFade&, const TriggerObject_struct*);
        rec->fire.peak = fireVolume;
        rec->fire.ownerID = obj->m_uniqueID;
        SetFireBounds(rec->fire, obj->m_trigger);
    }
    rec->m_type = type;""")
    # Update the source before the spatial layer sends its elevation and
    # direction to the mixer. Only the scripted volume word changes.
    anchor = "            float dz = listener.z - rec->m_position.z;"
    edit(schedule, anchor, anchor + """
            if (rec->fire.peak) rec->m_data[9] = rec->fire.advance(frames, dx, dy, dz);""")
    anchor = "        } else if (AEMS_UpdateEvent(rec->m_data, rec->m_handle, rec->elevation) < 0) {"
    edit(schedule, anchor, """        } else if (rec->fire.finished()) {
            AEMS_EndEvent(rec->m_data, rec->m_handle);
            rec->m_done = 1;
""" + anchor)
    edit(schedule, "            SendEndEvent(rec);\n            if (end) {",
         """            if (end && rec->fire.peak) {
                rec->fire.leaving = true;
                return;
            }
            SendEndEvent(rec);
            if (end) {""")
