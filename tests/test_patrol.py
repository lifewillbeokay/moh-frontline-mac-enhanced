"""Compile the same patrol gate against synthetic soldiers and a clearance probe."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include "Patrol.hpp"
#include <cassert>
using companion::XY;
using patrol::Stalls;

bool enhanced = true, g_bInMultiplayerMode = false;
bool EnhancedMissionEnabled() { return enhanced; }
struct { unsigned m_frame; float m_time; } g_aigAIFilterGlobalObject;
struct Scene { bool m_world = true; } g_scene;

struct CAIFilterRealVector3 { float field_0x0, field_0x4, field_0x8, pad; };
struct Segment {
    float t = .4f, m_step = .1f;
    float GetClosestParameter(float, const CAIFilterRealVector3&) { return t; }
} segment;
struct Path { Segment* m_segments = &segment; unsigned m_lastSegment = 3, m_id = 77; } path;
enum { SPLINE_ASTAR = 2 };
struct CAISplinePathTraversal {
    Segment* m_segment = &segment;
    Path* m_path = &path;
    unsigned m_state = SPLINE_ASTAR, m_segmentIndex = 0;
    float m_param = 0, m_point[3] = {0, -.85f, 0};
    void MakeModifiedNextPoint() {
        assert(m_param == segment.t);
        m_point[1] = .9f;
    }
};
enum { AISTATUS_TEAM, AISTATUS_HEALTH, AISTATUS_DEAD };
enum { AIMOVE_SPLINE = 1, AIMOVEPOINT_PATROL = 9, AIFLAG_FIRED = 1 };
struct AI {
    CAISplinePathTraversal m_splinePath;
    CAIFilterRealVector3 m_position{};
    int m_moveMode = AIMOVE_SPLINE, m_movePointType = AIMOVEPOINT_PATROL;
    bool m_pathDone = true, m_pTarget{}, m_nonAITarget{}, m_pFollowObject{}, m_pCoverPoint{}, m_atCoverPoint{};
    unsigned m_flags{};
    struct { int m_vars[3] = {2, 15, 0}; } m_status;
} ai;
struct ScriptClass { int m_numThreads = 1; } script;
struct Thread { int m_state = 13; } thread;
struct Script {
    int m_uniqueID = 530;
    ScriptClass* m_class = &script;
    Thread* m_threads = &thread;
    bool m_started = true;
} bs;
struct CAnimObject { bool m_attached{}; };
struct Soldier : CAnimObject {
    Soldier* GetSceneNode() { return this; }
    Soldier* AsSoldierObject() { return this; }
    Script* m_pScriptObject = &bs;
    bool m_fading{}, m_forced{}, m_falling{}, m_noGround{}, m_pMMG{}, m_attachedToLocation{};
    bool field_0x2454 = true, field_0x24B4 = true;
    struct { int m_size = 1; struct { bool m_pOther{}; XY m_normal{0,1}; } m_data[1]; } m_contacts;
} soldier;
struct CAIFilterObject { Soldier* m_pDoodad = &soldier; AI* m_pAIObject = &ai; } filter;
namespace companion {
enum class Terrain { Patrol };
int probes = 0;
bool open = true;
bool clear(Scene&, Soldier&, XY start, XY goal, Terrain t) {
    assert(t == Terrain::Patrol && start.y == 0 && goal.y == .9f);
    ++probes;
    return open;
}
}
#include "PatrolScene.hpp"

static bool update(unsigned frame) {
    g_aigAIFilterGlobalObject = {frame, frame / 60.f};
    return patrol::join(ai.m_splinePath, filter);
}
template<class T> void rejects(T& field, T disallowed) {
    T prior = field;
    field = disallowed;
    patrol::stalls = {};
    for (unsigned f=1; f<=160; ++f) assert(!update(f));
    field = prior;
}
int main() {
    for (int hz : {10, 30, 60, 120}) {
        Stalls s;
        for (int i=0; i<hz*2; ++i) {
            bool ok = s.ready(1, 2, 3, i+1, float(i)/hz, {i%2 ? .02f : -.02f,0}, 0, {0,-.85f}, {0,1});
            assert(ok == (i == (hz*5+3)/4));
        }
    }
    Stalls s;
    for (unsigned k=1; k<500; ++k) {
        assert(!s.ready(1, 2, 3, k, k/60.f, {float(k)*.01f,0}, 0, {0,-.85f}, {0,1}));
    }
    for (XY delta : {XY{0,-.3f}, XY{0,-1.1f}, XY{0,.85f}, XY{.8f,-.1f}}) {
        for (unsigned i=1; i<200; ++i) assert(!s.ready(1, 2, 3, i, i/60.f, {}, 0, delta, {0,1}));
    }
    assert(!patrol::away({0,-1},{0,1}) && !patrol::away({1,0},{0,1}));
    assert(!patrol::away({0,1.51f},{0,1}) && patrol::away({0,1},{0,1}));
    rejects(enhanced, false);
    rejects(g_bInMultiplayerMode, true);
    rejects(bs.m_uniqueID, -1);
    rejects(bs.m_started, false);
    rejects(script.m_numThreads, 0);
    rejects(ai.m_splinePath.m_state, 4u);
    rejects(ai.m_splinePath.m_segmentIndex, 1u);
    rejects(ai.m_splinePath.m_param, .1f);
    rejects(path.m_lastSegment, 0u);
    rejects(g_scene.m_world, false);
    rejects(ai.m_movePointType, 0);
    rejects(ai.m_pFollowObject, true);
    rejects(ai.m_nonAITarget, true);
    rejects(ai.m_atCoverPoint, true);
    rejects(soldier.m_pMMG, true);
    rejects(soldier.m_noGround, true);
    rejects(soldier.m_contacts.m_data[0].m_pOther, true);
    rejects(soldier.m_contacts.m_size, 0);
    rejects(soldier.m_contacts.m_size, 2);
    rejects(soldier.field_0x24B4, false);
    rejects(soldier.m_falling, true);
    rejects(soldier.m_forced, true);
    rejects(soldier.m_attached, true);
    rejects(ai.m_pathDone, false);
    rejects(ai.m_moveMode, 2);
    rejects(ai.m_pTarget, true);
    rejects(ai.m_pCoverPoint, true);
    rejects(ai.m_flags, 1u);
    rejects(ai.m_status.m_vars[AISTATUS_TEAM], 1);
    rejects(ai.m_status.m_vars[AISTATUS_DEAD], 15);
    rejects(ai.m_status.m_vars[AISTATUS_HEALTH], 0);
    rejects(segment.t, .9f);  // would skip a segment event
    assert(!companion::probes);

    // A full table never lends one soldier's elapsed time to another.
    // Missing one update releases an entry for a fresh full-length wait.
    Stalls crowded;
    for (unsigned f=1; f<=152; ++f) {
        if (f<=75) {
            for (int id=0; id<32; ++id)
                assert(!crowded.ready(id, 1, 1, f, f/60.f, {}, 0, {0,-.85f}, {0,1}));
        }
        assert(crowded.ready(45, 1, 1, f, f/60.f, {}, 0, {0,-.85f}, {0,1}) == (f==152));
    }

    // Keep two blocked patrols live together. A change of route or script
    // restarts only that actor's wait, even with the same contact and goal.
    patrol::stalls = {};
    for (unsigned f=1; f<=151; ++f) {
        bs.m_uniqueID = 530;
        path.m_id = 77;
        thread.m_state = 13;
        assert(update(f) == (f==76));
        bs.m_uniqueID = 74;
        path.m_id = f<36 ? 4 : 7;
        thread.m_state = f<76 ? 19 : 21;
        assert(update(f) == (f==151));
    }
    assert(companion::probes == 2);
    companion::probes = 0;
    for (unsigned f=1; f<=160; ++f) {
        const float sign = f%2 ? 1 : -1;
        assert(!s.ready(4, 1, 1, f, f/60.f, {}, 0, {0,-.8f}, {.4f*sign,.9165f}));
        assert(!s.ready(5, 1, 1, f, f/60.f, {}, sign, {0,-.8f}, {0,1}));
    }

    // Interruptions restart the wait. A blocked exit must not cause a
    // per-frame collision search. No changes to the real traversal or actor.
    patrol::stalls = {};
    for (unsigned i=1; i<=74; ++i) assert(!update(i));
    companion::open = false;
    for (unsigned i=76; i<=200; ++i) assert(!update(i));
    assert(companion::probes == 1);
    companion::open = true;
    assert(update(201) == false);
    for (unsigned i=202; i<227; ++i) assert(!update(i));
    assert(update(227) && companion::probes == 2);
    assert(ai.m_splinePath.m_param == 0 && ai.m_splinePath.m_point[1] == -.85f);
    assert(ai.m_position.field_0x0 == 0 && ai.m_position.field_0x4 == 0);
}
"""


class PatrolTests(unittest.TestCase):
    def test_join_conditions_and_timing(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "patrol"
            subprocess.run(
                ["c++", "-std=c++17", "-I", ROOT / "apple", "-x", "c++", "-", "-o", exe],
                input=CHECK, text=True, check=True,
            )
            subprocess.run([exe], check=True)
