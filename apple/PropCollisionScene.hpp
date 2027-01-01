// Included in scene.cpp before the fast collision pass.
#pragma once
#include "PropCollision.hpp"
#include "game/SClsnContact.h"
#include "game/projectilebullet.h"
#include "game/staticmesh.h"
#include "game/staticobjfactory.h"

extern "C" bool EnhancedMissionEnabled();

namespace prop_collision {
inline bool stationary(const CStaticObject& prop) {
    return prop.IsDrawEnabled() && prop.m_pathState == CStaticObject::PATH_NONE && !prop.IsScriptMoving();
}

inline bool debris(const CStaticObject& prop) {
    // The whole-object template for 2_3_chandelier_smash.msh. Hanging
    // chandeliers and other BasicNeutralObject props use different meshes.
    return prop.m_pMesh && !prop.m_numAnimFrames && stationary(prop) &&
           prop.m_pMesh == CStaticObjectFactory::GetStaticMesh(0x1943150F, -1);
}

inline bool eligible(const CStaticObject& prop, const char* script) {
    if (!script) return false;
    if (!std::strcmp(script, "Mortar")) return true;
    if (!std::strcmp(script, "BasicNeutralObject")) return debris(prop);
    // Leave scripted vehicles alone, including those paused on a path.
    return !std::strcmp(script, "KubelwagenIdle") && stationary(prop);
}

template <class Transform, class Visit>
inline bool scan(const CStaticObject& prop, Transform relative, Visit visit) {
    // Only read initialized static lists. Bound the work on unexpected models.
    auto* mesh = prop.m_pMesh->m_pData;
    if (!mesh || !mesh->m_chunks || mesh->m_numChunks <= 0 || mesh->m_numChunks > 64) return false;
    for (int i = 0; i < mesh->m_numChunks; ++i) {
        const MSHDisplayList* part = mesh->m_chunks[i].m_list;
        if (!part) return false;
        // The position array ends where the colour array starts in
        // this layout. Cross-check the packed count before indexing.
        unsigned counts;
        std::memcpy(&counts, part->unk_0x4, sizeof(counts));
        unsigned count = counts >> 16;
        if (!part->m_positions || part->m_colors.addr() - part->m_positions.addr() != 12 * count)
            return false;
        const MSHVertex_GC* list = part->m_list;
        const float* positions = part->m_positions;
        if (!triangles(reinterpret_cast<const uint8_t*>(list), part->m_size, part->m_flags,
                       reinterpret_cast<const uint8_t*>(positions), count, relative, visit))
            return false;
    }
    return true;
}

// Return false only for a confirmed gap. The ordinary earliest-hit
// comparison still resolves soldiers, terrain and any other cover.
inline bool keep(CCollision& clsn, CBullet& bullet, float dt) {
    // CWeapon assigns collision ID 3 to player projectiles, 9 to throws.
    if (bullet.m_collisionId != 3 || !EnhancedMissionEnabled() || g_bInMultiplayerMode) return true;
    auto* other = clsn.m_pNode0 == &bullet ? clsn.m_pNode1 : clsn.m_pNode0;
    auto* prop = other->AsStaticObject();
    auto* bs = prop ? prop->m_pScriptObject : nullptr;
    if (!bs || !bs->m_class || !eligible(*prop, bs->m_class->m_name)) return true;
    auto* shot = bullet.AsProjectile();
    if (!shot || !shot->m_pFiredBy || !shot->m_pFiredBy->AsPlayerObject() || !prop->m_pMesh ||
        prop->m_numAnimFrames || (prop->m_flags & 1) || !clsn.m_pContacts || clsn.m_numContacts != 1)
        return true;
    const auto& line = shot->m_worldFiber.GetLine();
    const auto& m = prop->m_tm.m;
    Vec dir{line.m_dir.x, line.m_dir.y, line.m_dir.z};
    if (!(dir.dot(dir) > 1e-12)) return true;
    auto relative = [&](Vec p) {
        auto axis = [&](int j, double start) {
            return (m[3][j] - start) + m[0][j] * p.x + m[1][j] * p.y + m[2][j] * p.z;
        };
        return Vec{axis(0, line.m_start.x), axis(1, line.m_start.y), axis(2, line.m_start.z)};
    };
    Hit hit;
    if (!scan(*prop, relative, [&](Vec a, Vec b, Vec c) { hit.test(dir, a, b, c); })) return true;
    if (hit.fraction > 1) return false;
    // CCollision::Test already shortened the time to the box entrance.
    // Recompute it from the full step, including sweeps starting inside.
    const float f = float(hit.fraction);
    clsn.m_fraction = f;
    clsn.m_time = dt * f;
    auto* contact = clsn.m_pContacts;
    contact->m_point =
        CVector3(line.m_start.x + f * dir.x, line.m_start.y + f * dir.y, line.m_start.z + f * dir.z);
    Vec n = hit.normal;
    double length = std::sqrt(n.dot(n));
    contact->m_normal = CVector3(n.x / length, n.y / length, n.z / length);
    return true;
}
} // namespace prop_collision
