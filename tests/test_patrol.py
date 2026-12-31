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
using patrol::Stall;

bool enhanced = true, g_bInMultiplayerMode = false;
bool EnhancedMissionEnabled() { return enhanced; }
struct {
    int mission = 1, stage = 4;
    int Get_currentMission() { return mission; }
    int Get_currentStage() { return stage; }
} g_Shell;
struct { unsigned m_frame; float m_time; } g_aigAIFilterGlobalObject;
struct Scene { bool m_world = true; } g_scene;

struct CAIFilterRealVector3 { float field_0x0, field_0x4, field_0x8, pad; };
struct Segment {
    float t = .4f, m_step = .1f;
    float GetClosestParameter(float, const CAIFilterRealVector3&) { return t; }
} segment;
struct CAISplinePathTraversal {
    Segment* m_segment = &segment;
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
struct ScriptClass { const char* m_name = "SoldierA_Roamer"; } script;
struct Script { int m_uniqueID = 530; ScriptClass* m_class = &script; bool m_started = true; } bs;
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
enum class Terrain { RailRamp };
int probes = 0;
bool open = true;
bool clear(Scene&, Soldier&, XY start, XY goal, Terrain t) {
    assert(t == Terrain::RailRamp && start.y == 0 && goal.y == .9f);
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
    patrol::stall = {};
    for (unsigned f=1; f<=160; ++f) assert(!update(f));
    field = prior;
}
int main() {
    for (int hz : {10, 30, 60, 120}) {
        Stall s;
        for (int i=0; i<hz*2; ++i) {
            bool ok = s.ready(i+1, float(i)/hz, {i%2 ? .02f : -.02f,0}, {0,-.85f}, {0,1});
            assert(ok == (i == (hz*5+3)/4));
        }
    }
    Stall s;
    for (unsigned k=1; k<500; ++k) {
        assert(!s.ready(k, k/60.f, {float(k)*.01f,0}, {0,-.85f}, {0,1}));
    }
    for (XY delta : {XY{0,-.3f}, XY{0,-1.1f}, XY{0,.85f}, XY{.8f,-.1f}}) {
        for (unsigned i=1; i<200; ++i) assert(!s.ready(i, i/60.f, {}, delta, {0,1}));
    }
    assert(!patrol::away({0,-1},{0,1}) && !patrol::away({1,0},{0,1}));
    assert(!patrol::away({0,1.51f},{0,1}) && patrol::away({0,1},{0,1}));
    rejects(enhanced, false);
    rejects(g_bInMultiplayerMode, true);
    rejects(g_Shell.mission, 2);
    rejects(g_Shell.stage, 3);
    rejects(bs.m_uniqueID, 531);
    rejects(script.m_name, "AlliedBuddy");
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

    // Interruptions restart the wait. A blocked exit must not cause a
    // per-frame collision search. No changes to the real traversal or actor.
    patrol::stall = {};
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
