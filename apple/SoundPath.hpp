// Included by sound.cpp. Only the game thread may query collision volumes.
#pragma once
#include "game/fiber.h"
#include "game/static_obj.h"
#include "game/world_object.h"

extern const u8 g_theCollisionTable[435];

namespace acoustics {
inline bool blocked(const float* ear, const CVector3& point, const CScene& scene) {
    if (!scene.m_world) return false;
    const auto* world = scene.m_world->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    if (!world) return false;

    CVector3 start(ear[0], ear[1], ear[2]);
    CVector3 d;
    d.Sub(point, start);
    float length = d.Length();
    if (!(length > .2f) || !isfinite(length)) return false;
    // Neither the floor a boot lands on nor the face struck by a bullet
    // should obstruct its own sound. Trim both ends of the segment.
    float t = .08f / length;
    CVolFiber ray(CVector3(start.x+t*d.x, start.y+t*d.y, start.z+t*d.z),
                  CVector3(point.x-t*d.x, point.y-t*d.y, point.z-t*d.z));
    CCollision hit;
    if (world->TestCollision(ray, hit, false) != CLSN_NONE) return true;

    // A door's live volume moves with its panel. Use the player collision
    // class, so an unlocked, non-solid trigger never becomes a sound barrier.
    for (auto* p = scene.m_pFirstStatic; p; p = p->m_pNextStatic) {
        const int id = p->GetCollisionId();
        if (id < 0 || id >= 29 || p->AsWeaponObject() || p->AsHierTankObject()) continue;
        // The pair (0, 1) also maps to index 1. Manor doors use class 0.
        const int type = g_theCollisionTable[id * (id + 1) / 2 + 1];
        if (!type) continue;
        const auto* volume = p->GetWorldBoundingVolume((ISceneNode::EVolumeType)(type - 1));
        CCollision panel;
        if (volume && volume->TestCollision(ray, panel, false) != CLSN_NONE && panel.m_fraction > 0)
            return true;
    }
    return false;
}

// The bank can outlive its emitter. Recheck one quarter of its voice slots
// per frame for moving listeners and doors. Never trace under the sound lock.
inline void refresh(const float* ear, const CScene& scene) {
    static unsigned phase;
    const unsigned first = phase++ % 4;
    auto& live = mixer::worldAudio.voices;
    mixer::WorldAudio::Voice snapshot[mixer::WorldAudio::voiceCount];
    SNDSYS_entercritical();
    for (unsigned i = first; i < mixer::WorldAudio::voiceCount; i += 4) snapshot[i] = live[i];
    SNDSYS_leavecritical();
    for (unsigned i = first; i < mixer::WorldAudio::voiceCount; i += 4) {
        auto& p = snapshot[i].point;
        if (p.elevation) p.blocked = blocked(ear, CVector3(p.x, p.y, p.z), scene);
    }
    SNDSYS_entercritical();
    for (unsigned i = first; i < mixer::WorldAudio::voiceCount; i += 4) {
        const auto& p = snapshot[i].point;
        auto& current = live[i].point;
        if (p.elevation && snapshot[i].handle == live[i].handle &&
            current.x == p.x && current.y == p.y && current.z == p.z)
            current.blocked = p.blocked;
    }
    SNDSYS_leavecritical();
}
} // namespace acoustics
