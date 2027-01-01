"""Fade fixed-position fire loops without moving the game's triggers."""

from sources import GAME, Sources


def integrate_fire(files: Sources) -> None:
    headers = "FrontlineDecompiled/include/game/"
    sound = GAME + "sound.cpp"
    schedule = GAME + "soundschedule.cpp"
    files.install(GAME, "FireFade.hpp")

    # Generic loops also play machinery. Check the table key and script
    # together. Exclude one-shots, attached voices and completion callbacks.
    script = GAME + "bsbifunc.cpp"
    files.after(script, '#include "game/soundschedule.h"', '\nextern "C" bool EnhancedMissionEnabled();')
    files.edit(script, "        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script);",
                """        const bool fire = bank == 446 && sound == 57 && !self && flags == -1 &&
            parms.m_positional && parms.m_scheduled && !parms.m_looped && parms.m_volume > 0 &&
            script && script->m_class && !g_bInMultiplayerMode && EnhancedMissionEnabled() &&
            (!strcmp(script->m_class->m_name, "PlaySoundLoop_1_3_Fire") ||
             !strcmp(script->m_class->m_name, "PlayFireLoopParent") ||
             !strcmp(script->m_class->m_name, "PlaySoundLoop"));
        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script, fire);""")
    files.edit(headers + "sound.h", "const CSoundTable::SSoundParms&, int, BSObject*);",
                "const CSoundTable::SSoundParms&, int, BSObject*, bool fire = false);")
    files.edit(sound, "                      BSObject* script) {",
                "                      BSObject* script, bool fire) {")
    # Preserve both game RNG draws even when reusing a fading voice.
    files.edit(sound, "    event[9] = parms.m_volume;", """    event[9] = parms.m_volume;
    if (fire) {
        const int resumed = g_SoundSchedule.ResumeFire(script);
        if (resumed >= 0) return resumed;
        event[9] = 0;
    }""")
    files.before(sound, "    if (parms.m_scheduled) {", '    if (fire && handle < 0) return handle;\n')
    files.edit(sound, "rangeScale, event[1] == 1, parms.m_looped);",
                "rangeScale, event[1] == 1, parms.m_looped, fire ? parms.m_volume : 0);")

    # Resolve once on first update, including a restored loop with no cached
    # bounds. Match a live trigger before reading the scheduled owner.
    files.before(GAME + "proxtrig.cpp", "static int g_PopUpMsgTimer;", '#include "FireFade.hpp"\n')
    files.edit(GAME + "proxtrig.cpp", "static inline bool IsLadder(const TriggerData* data) {",
                """void SetFireBounds(FireFade& fire, const BSObject* owner) {
    fire.radius = -1; // no cylinder, use the timed release
    for (int i = 0; i < g_pNumTriggers; ++i) {
        const auto& trigger = g_pTriggerObjects[i];
        if (!trigger.m_object || trigger.m_object != owner) continue;
        if (owner->m_uniqueID != fire.ownerID || !trigger.m_data) return;
        const auto* data = Data(&trigger);
        if (data->m_shape != TRIGGER_CYLINDER || !FireFade::stopsOnExit(data->m_playerLeave)) return;
        fire.radius = Fixed(data->m_size0);
        fire.top = Fixed(data->m_size1);
        fire.bottom = Fixed(data->m_size2);
        return;
    }
}

static inline bool IsLadder(const TriggerData* data) {""")
    files.edit(headers + "soundschedule.h", "EBSEventEnum, float, bool, int);",
                "EBSEventEnum, float, bool, int, int fireVolume = 0);\n    int ResumeFire(BSObject*);")
    files.before(schedule, "#define SOUND_SCHEDULE_SIZE 100", '#include "FireFade.hpp"\n')
    files.after(schedule, "    SoundScheduleRegistrationRecord() {}", '\n    FireFade fire;')
    files.edit(schedule, "void SoundSchedule::Update(int frames) {",
                """int SoundSchedule::ResumeFire(BSObject* owner) {
    for (auto* rec = m_head; rec; rec = rec->m_next) {
        if (rec->fire.leaving && rec->m_object == owner && rec->fire.ownerID == owner->m_uniqueID) {
            rec->fire.leaving = false;
            return rec->m_handle;
        }
    }
    return -1;
}

void SoundSchedule::Update(int frames) {""")
    files.edit(schedule, "bool tracked, int delay) {", """bool tracked, int delay, int fireVolume) {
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
    files.edit(schedule, "    rec->m_type = type;", """    rec->fire = {};
    if (fireVolume) {
        rec->fire.peak = fireVolume;
        rec->fire.ownerID = obj->m_uniqueID;
    }
    rec->m_type = type;""")
    files.edit(schedule,
               "            rec->m_data[rec->m_volumeIndex] = (int)(256.0f * (rec->m_volumeScale * Length(dx, dy, dz)));",
               """            const float distance = Length(dx, dy, dz);
            auto& fire = rec->fire;
            if (fire.peak) {
                extern void SetFireBounds(FireFade&, const BSObject*);
                if (fire.radius == 0) SetFireBounds(fire, rec->m_object);
                rec->m_data[9] = fire.advance(frames, dx, dy, dz);
            }
            rec->m_data[rec->m_volumeIndex] = (int)(256.f * fire.mixerDistance(distance, rec->m_volumeScale));""")
    files.before(schedule, "        } else if (AEMS_UpdateEvent(rec->m_data, rec->m_handle, rec->origin()) < 0) {",
                  """        } else if (rec->fire.finished()) {
            AEMS_EndEvent(rec->m_data, rec->m_handle);
            rec->m_done = 1;
""")
    files.edit(schedule, "            SendEndEvent(rec);\n            if (end) {",
                """            if (end && rec->fire.peak) {
                rec->fire.leaving = true;
                return;
            }
            SendEndEvent(rec);
            if (end) {""")
