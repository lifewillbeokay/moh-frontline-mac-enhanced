"""Fade fixed-position fire and ambient loops without moving the game's triggers."""

from sources import GAME, Sources


def integrate_fire(files: Sources) -> None:
    headers = "FrontlineDecompiled/include/game/"
    sound = GAME + "sound.cpp"
    schedule = GAME + "soundschedule.cpp"
    files.install(headers, "LoopFade.hpp")
    files.install(GAME, "LoopTrigger.hpp")
    for header in ("sound.h", "soundschedule.h"):
        files.after(headers + header, '#include "game_types.h"', '\n#include "game/LoopFade.hpp"')

    script = GAME + "bsbifunc.cpp"
    files.after(script, '#include "game/soundschedule.h"', '\nextern "C" bool EnhancedMissionEnabled();')
    files.edit(script, "        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script);",
               """        LoopFade loop;
        if (sound == 57 && !self && parms.m_positional && parms.m_scheduled &&
            !parms.m_looped && parms.m_volume > 0 && !g_bInMultiplayerMode && EnhancedMissionEnabled())
            loop = LoopFade::select(script, bank, flags, parms.m_volume);
        handle = PlayScriptedSound((ISceneNode*)self, pos, parms, flags, script, loop);""")
    files.edit(headers + "sound.h", "const CSoundTable::SSoundParms&, int, BSObject*);",
                "const CSoundTable::SSoundParms&, int, BSObject*, const LoopFade& loop = {});")
    files.edit(sound, "                      BSObject* script) {",
                "                      BSObject* script, const LoopFade& loop) {")
    files.before(sound, "    float rangeScale = (float)parms.m_rangeScale * 0.00390625f;",
                 "    CVector3 playerPos;\n")
    files.edit(sound, "        CVector3 playerPos;\n        if (player != NULL) {", "        if (player != NULL) {")
    # Preserve both game RNG draws even when reusing a fading fire.
    files.after(sound, "    event[9] = parms.m_volume;", """
    if (loop.ambient()) {
        loop.mixAmbient(event, playerPos.x - pos.x, playerPos.y - pos.y, playerPos.z - pos.z, rangeScale);
    } else if (loop.isFire()) {
        const int resumed = g_SoundSchedule.ResumeFire(script);
        if (resumed >= 0) return resumed;
        event[9] = 0;
    }""")
    files.before(sound, "    if (parms.m_scheduled) {", '    if (loop.isFire() && handle < 0) return handle;\n')
    files.edit(sound, "rangeScale, event[1] == 1, parms.m_looped);",
                "rangeScale, event[1] == 1, parms.m_looped, loop);")

    # Resolve once on first update, including a restored loop with no cached
    # bounds. Match a live trigger before reading the scheduled owner.
    files.edit(GAME + "proxtrig.cpp", "static inline bool IsLadder(const TriggerData* data) {",
                """#include "LoopTrigger.hpp"

void SetFireBounds(LoopFade& fire, const BSObject* owner) {
    fire.radius = -1; // no cylinder, use the timed release
    for (int i = 0; i < g_pNumTriggers; ++i) {
        const auto& trigger = g_pTriggerObjects[i];
        if (!trigger.m_object || trigger.m_object != owner) continue;
        if (owner->m_uniqueID != fire.ownerID || !trigger.m_data) return;
        const auto* data = Data(&trigger);
        if (data->m_shape != TRIGGER_CYLINDER || !LoopFade::contains(data->m_playerLeave, 67)) return;
        fire.radius = Fixed(data->m_size0);
        fire.top = Fixed(data->m_size1);
        fire.bottom = Fixed(data->m_size2);
        return;
    }
}

static inline bool IsLadder(const TriggerData* data) {""")
    files.edit(headers + "soundschedule.h", "EBSEventEnum, float, bool, int);",
                "EBSEventEnum, float, bool, int, const LoopFade& loop = {});\n    int ResumeFire(BSObject*);")
    files.after(schedule, "    SoundScheduleRegistrationRecord() {}", '\n    LoopFade loop;')
    files.edit(schedule, "void SoundSchedule::Update(int frames) {",
                """int SoundSchedule::ResumeFire(BSObject* owner) {
    for (auto* rec = m_head; rec; rec = rec->m_next) {
        if (rec->loop.leaving && rec->m_object == owner && rec->loop.ownerID == owner->m_uniqueID) {
            rec->loop.leaving = false;
            return rec->m_handle;
        }
    }
    return -1;
}

void SoundSchedule::Update(int frames) {""")
    files.edit(schedule, "bool tracked, int delay) {", """bool tracked, int delay, const LoopFade& loop) {
    // A release must give its scheduler slot back under pressure.
    if (!g_FreeRecordList) {
        for (auto* r = m_head; r; r = r->m_next) {
            if (!r->loop.leaving) continue;
            r->loop = {};
            RemoveSound(r->m_handle, true);
            break;
        }
        if (loop.isFire() && !g_FreeRecordList) {
            AEMS_EndEvent(data, handle);
            return;
        }
    }""")
    files.before(schedule, "    rec->m_type = type;", "    rec->loop = loop;\n")
    files.edit(schedule,
               "            rec->m_data[rec->m_volumeIndex] = (int)(256.0f * (rec->m_volumeScale * Length(dx, dy, dz)));",
               """            auto& loop = rec->loop;
            if (loop.ambient()) {
                loop.mixAmbient(rec->m_data, dx, dy, dz, rec->m_volumeScale);
            } else {
                if (loop.isFire()) {
                    extern void SetFireBounds(LoopFade&, const BSObject*);
                    if (loop.radius == 0) SetFireBounds(loop, rec->m_object);
                    rec->m_data[9] = loop.advance(frames, dx, dy, dz);
                }
                const float distance = Length(dx, dy, dz);
                rec->m_data[rec->m_volumeIndex] = (int)(256.f * loop.mixerDistance(distance, rec->m_volumeScale));
            }""")
    files.before(schedule, "        } else if (AEMS_UpdateEvent(rec->m_data, rec->m_handle, rec->origin()) < 0) {",
                  """        } else if (rec->loop.finished()) {
            AEMS_EndEvent(rec->m_data, rec->m_handle);
            rec->m_done = 1;
""")
    files.edit(schedule, "            SendEndEvent(rec);\n            if (end) {",
                """            if (end && rec->loop.isFire()) {
                rec->loop.leaving = true;
                return;
            }
            SendEndEvent(rec);
            if (end) {""")
