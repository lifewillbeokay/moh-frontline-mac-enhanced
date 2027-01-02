// Included in cdbobject.cpp before the nearest line contact is selected.
#pragma once
#include "PropCollision.hpp"
#include "RubblePatches.hpp"
#include "game/ShellMenu.h"
#include "game/scene.h"
#include "game/world_object.h"

extern "C" bool EnhancedMissionEnabled();

namespace rubble {
using prop_collision::Hit;
using prop_collision::Vec;

double firstHit(const uint8_t*, unsigned, const uint8_t*, unsigned, Vec, Vec);

inline Vec xyz(const CVector3& p) { return {p.x, p.y, p.z}; }

// Include neighboring masonry. The display tree's boxes have unit axes
// with their half lengths in w. Reject only a fully separated segment.
inline bool scan(const CPTHeader& mesh, Vec start, Vec dir, Hit& hit) {
    for (int i = 0; i < mesh.m_numNodes; ++i) {
        const auto& node = mesh.m_nodes[i];
        if (!node.m_numChunks) continue;
        const Vec offset = start - xyz(node.m_center);
        auto outside = [&](const CVector3& axis) {
            double a = offset.dot(xyz(axis)), b = a + dir.dot(xyz(axis));
            double h = axis.w + .005;
            return (a > h && b > h) || (a < -h && b < -h);
        };
        if (outside(node.m_axisX) || outside(node.m_axisY) || outside(node.m_axisZ)) continue;
        if (!node.m_chunks) return false;
        for (int j = 0; j < node.m_numChunks; ++j) {
            const CPTDisplayList* part = node.m_chunks[j].m_list;
            if (!part || part->m_flags || !part->m_positions || !part->m_colors) return false;
            // Require byte indices and contiguous position/colour arrays.
            unsigned bytes = part->m_colors.addr() - part->m_positions.addr();
            if (bytes % 12 || bytes > 256 * 12) return false;
            const gcVertex* list = part->m_list;
            const float* pos = part->m_positions;
            double f = firstHit(reinterpret_cast<const uint8_t*>(list), part->m_size,
                                reinterpret_cast<const uint8_t*>(pos), bytes / 12, start, dir);
            if (f < 0) return false;
            if (f < hit.fraction) hit.fraction = f;
        }
    }
    return true;
}

// A step can end between the two sides of a patch. Find the entire
// crossing even then, so both faces use the same clearance and backstop.
inline bool clear(const CCompartment& area, const Patch& patch, const CLine3& line, double fraction) {
    const CDBTri* tris = area.m_cdb->m_tris;
    constexpr double behind = 1.3, span = 6; // Every listed patch is narrower than 1.3 m.
    Vec d = xyz(line.m_dir);
    double length = std::sqrt(d.dot(d));
    if (!(length > 1e-6)) return false;
    auto along = [&](double m) { return Vec{d.x * m, d.y * m, d.z * m}; };
    Vec start = xyz(line.m_start) - along(behind / length - fraction);
    Vec dir = along(span / length);
    auto crossing = [&](const CDBTri& tri) {
        auto vertex = [&](int j) {
            const auto& v = *tri.m_verts[j];
            return Vec{v.x, v.y, v.z} - start;
        };
        Hit hit;
        hit.test(dir, vertex(0), vertex(1), vertex(2));
        return hit.fraction * span;
    };
    double first = behind, last = behind;
    for (auto i : patch.faces) {
        if (!i) break;
        double distance = crossing(tris[i]);
        if (distance > span) continue;
        if (distance < first) first = distance;
        if (distance > last) last = distance;
    }
    start = start - along((behind - first) / length);
    double stop = span * 2;
    for (auto i : patch.back) {
        if (!i) break;
        const auto& tri = tris[i];
        if (tri.m_texSwap != -1 || tri.m_passThru || tri.m_lineSkip) return false;
        double distance = crossing(tri);
        if (distance < stop) stop = distance;
    }
    Hit visible;
    return stop <= span && stop > behind + (last - first) + .25 &&
           scan(*area.m_header, start, dir, visible) &&
           std::abs(visible.fraction * span - stop) < .005;
}

inline bool gap(const CCollision& hit, const CDBTri* face, const CLine3& line) {
    if (!hit.m_pNode0 || !hit.m_pNode1 || !hit.m_pContacts || !(hit.m_flags & CLSN_FLAG_NEAREST) ||
        face->m_texSwap != -1 || face->m_lineSkip || face->m_passThru || g_bInMultiplayerMode) return false;
    int stage = g_Shell.Get_currentMission() * 10 + g_Shell.Get_currentStage();
    if ((stage != 22 && stage != 31 && stage != 33) || !EnhancedMissionEnabled()) return false;

    auto* world = g_scene.m_world;
    auto* other = hit.m_pNode0 == world ? hit.m_pNode1 : hit.m_pNode1 == world ? hit.m_pNode0 : nullptr;
    auto* bullet = other ? other->AsBullet() : nullptr;
    auto* shot = bullet && bullet->m_collisionId == 3 ? bullet->AsProjectile() : nullptr;
    if (!shot || !shot->m_pFiredBy || !shot->m_pFiredBy->AsPlayerObject()) return false;

    // Only the loaded compartment that owns this face can identify its index.
    auto& rooms = world->m_compartments;
    for (auto* p = rooms.begin(); p != rooms.end(); p = p->next) {
        const auto& area = p->value;
        if (area.m_evict || !area.m_cdb || !area.m_cdb->m_tris) continue;
        const CDBTri* tris = area.m_cdb->m_tris;
        auto index = (uintptr_t(face) - uintptr_t(tris)) / sizeof(CDBTri);
        if (index >= area.m_cdb->m_numTris || face != tris + index) continue;
        if (!area.m_header || !area.m_header->m_nodes) return false;
        for (const Patch& patch : patches) {
            if (patch.stage != stage || patch.room != area.m_index || patch.surface != face->m_surfaceType ||
                patch.triangles != area.m_cdb->m_numTris || patch.nodes != area.m_header->m_numNodes) continue;
            for (auto i : patch.faces) {
                if (!i || i > index) break;
                if (i == index) return clear(area, patch, line, hit.m_fraction);
            }
        }
        return false;
    }
    return false;
}
} // namespace rubble
