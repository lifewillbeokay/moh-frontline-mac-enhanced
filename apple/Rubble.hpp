// Included in cdbobject.cpp before the nearest line contact is selected.
#pragma once
#include "PropCollision.hpp"
#include <initializer_list>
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
            // Both compartments use byte indices and contiguous position/colour arrays.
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

// Only look through a patch if the first drawn surface agrees with a
// known solid backstop. This check never moves a bullet to that surface.
inline bool clear(const CCompartment* area, const CDBTri* face, const CLine3& line, Vec point,
                  int faces, int nodes, std::initializer_list<int> patch, std::initializer_list<int> back) {
    if (!area || area->m_evict || !area->m_cdb || !area->m_header ||
        area->m_cdb->m_numTris != faces || area->m_header->m_numNodes != nodes ||
        !area->m_cdb->m_tris || !area->m_header->m_nodes) return false;
    const CDBTri* tris = area->m_cdb->m_tris;
    bool matched = false;
    for (int i : patch) if (face == tris + i) matched = true;
    if (!matched) return false;

    // Look back farther than either patch's diameter so both faces
    // get checked even when a physics step ends inside the rubble.
    constexpr double behind = 1.3, span = 6;
    Vec d = xyz(line.m_dir);
    double length = std::sqrt(d.dot(d));
    if (!(length > 1e-6)) return false;
    auto along = [&](double m) { return Vec{d.x * m, d.y * m, d.z * m}; };
    Vec start = point - along(behind / length), dir = along(span / length);
    Hit stop, visible;
    for (int i : back) {
        const auto& tri = tris[i];
        if (tri.m_texSwap != -1 || tri.m_passThru || tri.m_lineSkip) return false;
        auto vertex = [&](int j) {
            const auto& v = *tri.m_verts[j];
            return Vec{v.x, v.y, v.z} - start;
        };
        stop.test(dir, vertex(0), vertex(1), vertex(2));
    }
    return stop.fraction <= 1 && stop.fraction * span > behind + .25 &&
           scan(*area->m_header, start, dir, visible) &&
           std::abs(visible.fraction - stop.fraction) * span < .005;
}

inline bool gap(const CCollision& hit, const CDBTri* face, const CLine3& line) {
    if (!hit.m_pNode0 || !hit.m_pNode1 || !hit.m_pContacts || !(hit.m_flags & CLSN_FLAG_NEAREST) ||
        (face->m_surfaceType != 0 && face->m_surfaceType != 3) || face->m_texSwap != -1 ||
        g_bInMultiplayerMode || g_Shell.Get_currentMission() != 3 || g_Shell.Get_currentStage() != 3 ||
        !EnhancedMissionEnabled()) return false;

    auto* world = g_scene.m_world;
    auto* other = hit.m_pNode0 == world ? hit.m_pNode1 : hit.m_pNode1 == world ? hit.m_pNode0 : nullptr;
    auto* bullet = other ? other->AsBullet() : nullptr;
    auto* shot = bullet && bullet->m_collisionId == 3 ? bullet->AsProjectile() : nullptr;
    if (!shot || !shot->m_pFiredBy || !shot->m_pFiredBy->AsPlayerObject()) return false;

    // Arnhem Knights, US rev 0. Each list names the CDB faces sharing
    // the rendered patch's perimeter, followed by the ground or wall.
    Vec point = xyz(hit.m_pContacts->m_point);
    if (face->m_surfaceType == 0)
        return clear(world->GetCompartment(6), face, line, point, 6356, 171,
                     {2380, 2389, 2394, 2395, 2439}, {3198, 3108, 2934});
    return clear(world->GetCompartment(7), face, line, point, 5914, 191,
                 {4201, 4211, 4237, 4241, 4276, 4277, 4294,
                  4334, 4338, 4339, 4381, 4382, 4462, 4499}, {33});
}
} // namespace rubble
