// Included in Soldier_object.cpp. The balcony and the street beneath it
// both leave the collision world when the player returns past the cells.
#pragma once
#include <cstring>

static bool waitForBalcony(CSoldierObject& soldier) {
    if (!EnhancedMissionEnabled() || g_bInMultiplayerMode ||
        g_Shell.Get_currentMission() != 2 || g_Shell.Get_currentStage() != 3)
        return false;

    // Prisoner_Buddy state 3 walks to the balcony. State 8 owns the jump.
    auto* script = soldier.m_pScriptObject;
    if (!script || !script->m_started || !script->m_class || !script->m_threads ||
        !script->m_class->m_numThreads || script->m_threads[0].m_state != 3 ||
        std::strcmp(script->m_class->m_name, "Prisoner_Buddy") != 0)
        return false;

    auto* filter = soldier.m_aiDoodad.m_pFilter;
    auto* ai = filter ? filter->m_pAIObject : nullptr;
    if (!ai || ai->m_moveMode != AIMOVE_SPLINE || !g_scene.m_world) return false;
    const auto& walk = ai->m_splinePath;
    if (!walk.m_path || walk.m_path->m_id != 50 || walk.m_segmentIndex < 28) return false;

    // Collision is removed one update before the cache entry disappears.
    auto* balcony = g_scene.m_world->GetCompartment(14);
    return !balcony || balcony->m_evict;
}
