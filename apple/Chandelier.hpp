// The box test orders contacts from the static object to the player's capsule.
// Refine every step of the engine's contact search, including the bisections.
#include "game/cdbgeom.h"

namespace prop_collision {
int movement(CCollision& clsn, int original, bool record) {
    auto* prop = clsn.m_pNode0->AsStaticObject();
    if (!prop || g_bInMultiplayerMode || !EnhancedMissionEnabled() || !debris(*prop)) return original;

    auto* bs = prop->m_pScriptObject;
    if (!bs || !bs->m_class || std::strcmp(bs->m_class->m_name, "BasicNeutralObject")) return original;

    const auto& capsule = clsn.m_pNode1->AsPlayerObject()->m_worldCapsule;
    CVector3 lo, hi;
    capsule.GetExtents(lo, hi);
    const auto& tm = prop->m_tm;
    auto world = [&](Vec p) {
        CVector3 v;
        tm.TransformPoint(v, CVector3(p.x, p.y, p.z));
        return Vec{v.x, v.y, v.z};
    };
    int result = CLSN_NONE;
    // ConstrainVelocity can slide along one plane, follow the crease
    // between two, or stop in a corner. Keep distinct normals so the
    // player cannot alternate between two arms and slip through them.
    SClsnContact contacts[3];
    int count = 0;
    auto collect = [&](const SClsnContact& contact) {
        int i = 0;
        for (; i < count; ++i) {
            const auto& a = contacts[i].m_normal;
            const auto& b = contact.m_normal;
            if (a.x * b.x + a.y * b.y + a.z * b.z > .99f) {
                if (contacts[i].m_depth <= contact.m_depth) return;
                break;
            }
        }
        if (i == 3) return;
        if (i == count) ++count;
        contacts[i] = contact;
        contacts[i].m_pVolume = nullptr;
    };
    CCollision scratch;
    auto test = [&](Vec a, Vec b, Vec c) {
        if (result == CLSN_PENETRATING) return;
        auto outside = [](double x, double y, double z, float low, float high) {
            return (x < low && y < low && z < low) || (x > high && y > high && z > high);
        };
        if (outside(a.x, b.x, c.x, lo.x, hi.x) || outside(a.y, b.y, c.y, lo.y, hi.y) ||
            outside(a.z, b.z, c.z, lo.z, hi.z)) return;
        Vec n = (b - a).cross(c - a);
        if (n.dot(n) < 1e-14) return; // strip connectors
        CCDBTriangle tri;
        tri.m_v0 = CVector3(a.x, a.y, a.z);
        tri.m_v1 = CVector3(b.x, b.y, b.z);
        tri.m_v2 = CVector3(c.x, c.y, c.z);
        int state = tri.TestCollision(capsule, scratch, nullptr, record);
        if (scratch.m_pContacts) {
            collect(*scratch.m_pContacts);
            scratch.ClearContacts();
        }
        if (state > result) result = state;
    };
    if (!scan(*prop, world, test)) return original;
    if (record) {
        clsn.ClearContacts();
        clsn.m_result = result;
        if (result == CLSN_TOUCHING)
            for (int i = 0; i < count; ++i) clsn.AddContact(contacts[i]);
    }
    return result;
}
} // namespace prop_collision
