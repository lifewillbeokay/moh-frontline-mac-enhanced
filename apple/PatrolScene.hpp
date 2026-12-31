// Included once in scene.cpp with the shared level-ground clearance test.
#pragma once
#include "Patrol.hpp"

namespace patrol {
static Stall stall;

// Called only when the normal arrival check failed on the first segment.
// Keep the original path, movement, collision, turn and script event code.
bool join(CAISplinePathTraversal& walk, CAIFilterObject& filter) {
    if (!EnhancedMissionEnabled() || g_bInMultiplayerMode ||
        g_Shell.Get_currentMission() != 1 || g_Shell.Get_currentStage() != 4)
        return false;

    auto* node = filter.m_pDoodad ? filter.m_pDoodad->GetSceneNode() : nullptr;
    auto* s = node ? node->AsSoldierObject() : nullptr;
    auto* bs = s ? s->m_pScriptObject : nullptr;
    if (!bs || bs->m_uniqueID != 530 || !bs->m_class ||
        std::strcmp(bs->m_class->m_name, "SoldierA_Roamer"))
        return false;

    auto* ai = filter.m_pAIObject;
    if (!ai || &ai->m_splinePath != &walk || ai->m_moveMode != AIMOVE_SPLINE ||
        ai->m_movePointType != AIMOVEPOINT_PATROL || !ai->m_pathDone ||
        ai->m_pTarget || ai->m_nonAITarget || ai->m_pFollowObject || ai->m_pCoverPoint ||
        ai->m_atCoverPoint || (ai->m_flags & AIFLAG_FIRED) || ai->m_status.m_vars[AISTATUS_TEAM] != 2 ||
        ai->m_status.m_vars[AISTATUS_HEALTH] <= 0 || ai->m_status.m_vars[AISTATUS_DEAD] ||
        !bs->m_started || s->m_fading || s->m_forced || s->m_falling || s->m_noGround ||
        !s->field_0x2454 || s->m_pMMG || s->CAnimObject::m_attached || s->m_attachedToLocation ||
        !s->field_0x24B4 || s->m_contacts.m_size != 1 || s->m_contacts.m_data[0].m_pOther ||
        !walk.m_segment || walk.m_param != 0.f || !g_scene.m_world) {
        stall = {};
        return false;
    }

    const auto& wall = s->m_contacts.m_data[0].m_normal;
    const XY normal{wall.x, wall.y};
    const XY pos{ai->m_position.field_0x0, ai->m_position.field_0x4};
    const XY start{walk.m_point[0], walk.m_point[1]};
    const auto& clock = g_aigAIFilterGlobalObject;
    if (!stall.ready(clock.m_frame, clock.m_time, pos, start - pos, normal)) return false;

    // Preview exactly the target that GetNextPointForward will pick. Never
    // finish a segment early or skip a script event to escape an obstacle.
    auto preview = walk;
    const CAIFilterRealVector3 here{pos.x, pos.y, ai->m_position.field_0x8, {}};
    const float t = preview.m_segment->GetClosestParameter(0.f, here);
    if (!(t >= 0 && t + 4.f * preview.m_segment->m_step < 1.f)) return false;
    preview.m_param = t;
    preview.MakeModifiedNextPoint();
    const XY goal{preview.m_point[0], preview.m_point[1]};
    return away(goal - pos, normal) &&
           companion::clear(g_scene, *s, pos, goal, companion::Terrain::RailRamp);
}
} // namespace patrol
