// Included by the native weapon implementation in the private build.
#pragma once
#include "Cover.hpp"
#include "game/Soldier_object.h"
#include "game/AIFilter.h"
#include "game/AIObject.h"
#include "game/ShellMenu.h"
#include "game/projectilebullet.h"
#include "game/static_obj.h"
#include "game/surfacetype.h"

extern "C" bool EnhancedCover();
extern const u8 g_theCollisionTable[435];

namespace cover {
inline bool solidWorld(CWorldObject& world, const SClsnContact& hit) {
    const auto* poly = hit.m_pPoly;
    if (!poly || (poly->m_surfaceType >= 0 && CSurfaceType::IsShootThru(poly->m_surfaceType)))
        return false;
    // Match the world's treatment of breakable surfaces without swapping one.
    const int swap = poly->GetTexSwap();
    if (swap < 0)
        return true;
    auto& areas = world.m_compartments;
    for (auto* c = areas.begin(); c != areas.end(); c = c->next) {
        if (hit.m_pVolume == c->value.GetLocalBoundingVolume((ISceneNode::EVolumeType)0))
            return !c->value.TextureSwapCollisionDisabled(swap);
    }
    return false;
}

inline float worldHit(CWorldObject& world, const CVector3& start, const CVector3& tip, float length) {
    const auto* volume = world.GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    // A pane of glass can sit in front of a solid wall. Walk only this short
    // segment, advancing 1 mm past each nonblocking surface.
    float offset = 0.f;
    for (int pass = 0; volume && offset < 1.f && pass < 8; ++pass) {
        CVector3 from(start.x + offset * (tip.x - start.x), start.y + offset * (tip.y - start.y),
                      tip.z);
        CCollision hit;
        hit.m_flags |= CLSN_FLAG_NEAREST;
        if (volume->TestCollision(CVolFiber(from, tip), hit, true) != CLSN_TOUCHING ||
            !hit.m_pContacts || !(hit.m_fraction >= 0.f && hit.m_fraction <= 1.f))
            break;
        float fraction = offset + (1.f - offset) * hit.m_fraction;
        if (solidWorld(world, *hit.m_pContacts))
            return fraction;
        offset = fraction + 0.001f / length;
    }
    return 2.f;
}

inline float obstruction(const CVector3& start, const CVector3& tip, float length, CWorldObject* world,
                         CStaticObject* props) {
    float best = world ? worldHit(*world, start, tip, length) : 2.f;
    const CVolFiber segment(start, tip);
    // Doors are scene objects. Use their current collision volume and the
    // same collision table as a real enemy round, never an AI vision ray.
    for (auto* prop = props; prop; prop = prop->m_pNextStatic) {
        const int index = pairIndex(prop->GetCollisionId());
        if (index < 0 || (prop->m_flags & 1) || prop->AsWeaponObject() || prop->AsHierTankObject())
            continue;
        const int type = g_theCollisionTable[index];
        if (!type)
            continue;
        const auto* volume = prop->GetWorldBoundingVolume((ISceneNode::EVolumeType)(type - 1));
        CCollision hit;
        hit.m_flags |= CLSN_FLAG_NEAREST;
        if (volume && volume->TestCollision(segment, hit, true) == CLSN_TOUCHING &&
            hit.m_fraction > 0.f && hit.m_fraction <= 1.f && hit.m_fraction < best)
            best = hit.m_fraction;
    }
    return best;
}

inline bool prepare(CWeapon& gun, CVector3& origin) {
    if (!gun.m_pHolder || !eligible(EnhancedCover(), g_bInMultiplayerMode,
                                    gun.m_pProperties->m_isProjectile != 0, gun.m_clsnId))
        return false;
    auto* soldier = gun.m_pHolder->AsSoldierObject();
    if (!soldier)
        return false;
    const bool held = soldier->m_curWeapon >= 0 && soldier->m_curWeapon < SOLDIER_NUM_WEAPONS &&
                      soldier->m_pWeapons[soldier->m_curWeapon] == &gun &&
                      soldier->m_pMMGWeapon != &gun;
    auto* filter = soldier->m_aiDoodad.m_pFilter;
    auto* ai = filter ? filter->m_pAIObject : nullptr;
    if (!ai || !heldEnemy(ai->m_status.m_vars[5], soldier->GetCollisionId(), held))
        return false;
    CVector3 center;
    soldier->GetPosition(center);
    retract(center, origin, [](const auto& a, const auto& b, float length) {
        return obstruction(a, b, length, g_scene.m_world, g_scene.m_pFirstStatic);
    });
    return true;
}
} // namespace cover
