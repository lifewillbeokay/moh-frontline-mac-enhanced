// Included once in scene.cpp, between player input and the contact solver.
#pragma once
#include "Companion.hpp"
#include "game/AIObject.h"
#include "game/Soldier_object.h"
#include "game/SClsnContact.h"
#include "game/capsule.h"
#include "game/fiber.h"

extern "C" bool EnhancedMissionEnabled();
extern bool CompanionInput(CPlayerObject&, CVector3&);

namespace companion {
static CAnimObject* tracked;
static Recovery recovery;

static void reset() {
    tracked = nullptr;
    recovery = {};
}

static bool eligible(CSoldierObject& s) {
    auto* bs = s.m_pScriptObject;
    auto* filter = s.m_aiDoodad.m_pFilter;
    auto* ai = filter ? filter->m_pAIObject : nullptr;
    return s.GetCollisionId() == 5 && bs && bs->m_started && bs->m_class && bs->m_threads &&
           bs->m_class->m_numThreads && roaming(bs->m_class->m_name, bs->m_threads[0].m_state) &&
           ai && ai->m_status.m_vars[AISTATUS_TEAM] == 1 && ai->m_status.m_vars[AISTATUS_HEALTH] > 0 &&
           !ai->m_status.m_vars[AISTATUS_DEAD] && !ai->m_pTarget && !ai->m_nonAITarget &&
           !ai->m_pCoverPoint && !ai->m_atCoverPoint && ai->m_moveMode == AIMOVE_NONE &&
           !(ai->field_0x1A8 & 3) && !(ai->m_flags & AIFLAG_FIRED) && !s.m_pMMG &&
           !s.m_fading && !s.m_forced && !s.m_falling && !s.m_noGround && s.field_0x2454 &&
           !s.CAnimObject::m_attached && !s.m_attachedToLocation &&
           XY{s.m_velocity.x, s.m_velocity.y}.squared() < .01f * .01f;
}

static bool solid(int id, int actor) {
    if (id < 0 || id >= 29) return false;
    int index = id > actor ? actor + id * (id + 1) / 2 : id + actor * (actor + 1) / 2;
    return g_theCollisionTable[index] != 0;
}

template<class Shape>
static bool obstructed(CScene& scene, const IVolume& world, const Shape& shape, int actor = 5) {
    CCollision hit;
    if (world.TestCollision(shape, hit, false) != CLSN_NONE) return true;
    for (auto* prop = scene.m_pFirstStatic; prop; prop = prop->m_pNextStatic) {
        const int id = prop->GetCollisionId();
        if (!solid(id, actor) && !solid(id, 1)) continue;
        const auto* volume = prop->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
        if (volume && volume->TestCollision(shape, hit, false) != CLSN_NONE) return true;
    }
    return false;
}

// The large player-contact sphere can extend through a wall or closed door.
static bool separated(CScene& scene, CPlayerObject& player, CSoldierObject& ally) {
    const auto* world = scene.m_world->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    const auto* p = player.m_tm.m[3];
    const auto* a = ally.m_tm.m[3];
    if (!world) return true;
    for (float h : {.7f, 1.25f}) {
        CVolFiber ray(CVector3(p[0], p[1], p[2] - .4f + h), CVector3(a[0], a[1], a[2] + h));
        if (obstructed(scene, *world, ray)) return true;
    }
    return false;
}

// Sample the whole route at most 20 cm apart, including the landing.
// The slightly enlarged body overlaps between samples.
enum class Terrain { Level, RailRamp };

static bool clear(CScene& scene, CSoldierObject& s, XY start, XY end, Terrain terrain = Terrain::Level) {
    const auto* world = scene.m_world->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    if (!world) return false;
    const float z = s.m_tm.m[3][2];
    const int actor = s.GetCollisionId();
    if (actor < 0 || actor >= 29) return false;
    const bool ramp = terrain == Terrain::RailRamp;
    float feet = z;
    const XY delta = end - start;
    const int count = 1 + int(5 * std::sqrt(delta.squared()));
    for (int i = 1; i <= count; ++i) {
        const XY q = start + delta * (float(i) / count);
        CCollision floor;
        floor.m_flags |= CLSN_FLAG_NEAREST;
        CVolFiber down(CVector3(q.x, q.y, z + (ramp ? .30f : .13f)), CVector3(q.x, q.y, z - .17f));
        if (world->TestCollision(down, floor, true) != CLSN_TOUCHING ||
            !floor.m_pContacts || std::fabs(floor.m_pContacts->m_normal.z) < (ramp ? .65f : .90f))
            return false;

        if (ramp) {
            // DetectGround keeps the root .04 above the floor. Follow
            // the short incline beside the track, rejecting sudden ledges.
            float next = floor.m_pContacts->m_point.z + .04f;
            if (std::fabs(next - feet) > .22f) return false;
            feet = next;
        }
        CVolCapsule body;
        body.m_radius = .30f;
        body.m_line.SetSE(CVector3(q.x, q.y, feet + .48f), CVector3(q.x, q.y, feet + 1.42f));
        if (obstructed(scene, *world, body, actor)) return false;
        CCollision hit;
        for (auto* a = scene.m_pFirstAnim; a; a = a->m_pNextAnim) {
            if (a == &s || !solid(a->GetCollisionId(), actor)) continue;
            auto* volume = a->GetWorldBoundingVolume((ISceneNode::EVolumeType)1);
            if (volume && volume->TestCollision(body, hit, false) != CLSN_NONE) return false;
        }
    }
    return true;
}

static void update(CScene& scene, float dt) {
    if (!EnhancedMissionEnabled() || g_bInMultiplayerMode) return;
    auto* p = scene.GetPlayer(0);
    if (!p || !scene.m_world || p->GetCollisionId() != 1 || p->m_dead || p->m_deathTime > 0 ||
        p->m_onMG || p->m_mounting || p->m_attached || p->m_onPath || p->m_climbing ||
        p->m_flying || p->m_jumping || p->m_falling || !p->m_onGround)
        return reset();

    // The previous substep's contacts are still available after BeginUpdate.
    // Compare addresses first. Never dereference a contact after removal.
    CAnimObject* touched = nullptr;
    for (int i = 0; i < p->m_contacts.m_size; ++i) {
        auto* a = p->m_contacts.m_data[i].m_pOther;
        if (!a) continue;
        if (touched && touched != a) return reset();
        touched = a;
    }
    if (recovery.remaining <= 0 && touched != tracked) {
        reset();
        tracked = touched;
    }
    if (!tracked) return;
    CVector3 wish;
    if (!CompanionInput(*p, wish)) return reset();
    for (auto* a = scene.m_pFirstAnim; a; a = a->m_pNextAnim) {
        if (a != tracked) continue;
        auto* s = a->AsSoldierObject();
        if (!s || !eligible(*s) || std::fabs(p->m_tm.m[3][2] - s->m_tm.m[3][2] - .4f) > .35f)
            return reset();
        // Check the line between them only when starting a search.
        bool checked = recovery.remaining > 0;
        bool blocked = false;
        XY velocity = recovery.update(dt, {p->m_tm.m[3][0], p->m_tm.m[3][1]},
                                     {s->m_tm.m[3][0], s->m_tm.m[3][1]}, {wish.x, wish.y},
                                     touched == a, [&](XY from, XY to) {
                                         if (!checked) blocked = separated(scene, *p, *s);
                                         checked = true;
                                         return !blocked && clear(scene, *s, from, to);
                                     });
        // UpdateAnimation rebuilds horizontal velocity next tick. Leave
        // animation state, vertical motion, collision and script goals alone.
        if (velocity.squared() > 0) {
            s->m_velocity.x = velocity.x;
            s->m_velocity.y = velocity.y;
        }
        return;
    }
    reset();
}
} // namespace companion
