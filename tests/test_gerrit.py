"""Exercise the same escort guard as the Enhanced soldier update."""

import unittest

from native import check_cpp

CHECK = r"""
#include <cassert>
bool enhanced = true, g_bInMultiplayerMode = false;
bool EnhancedMissionEnabled() { return enhanced; }
struct {
    int mission = 2, stage = 3;
    int Get_currentMission() { return mission; }
    int Get_currentStage() { return stage; }
} g_Shell;
struct Floor { bool m_evict = false; } floor14;
struct World {
    Floor* loaded = nullptr;
    Floor* GetCompartment(int id) { assert(id == 14); return loaded; }
} world;
struct { World* m_world = &world; } g_scene;

enum { AIMOVE_SPLINE = 1 };
struct Class { int m_numThreads = 3; const char* m_name = "Prisoner_Buddy"; } cls;
struct Thread { int m_state = 3; } thread;
struct Script { bool m_started = true; Class* m_class = &cls; Thread* m_threads = &thread; } script;
struct Path { int m_id = 50; } path;
struct Walk { Path* m_path = &path; unsigned m_segmentIndex = 28; };
struct AI { Walk m_splinePath; int m_moveMode = AIMOVE_SPLINE; } ai;
struct Filter { AI* m_pAIObject = &ai; } filter;
struct Doodad { Filter* m_pFilter = &filter; };
struct CSoldierObject { Script* m_pScriptObject = &script; Doodad m_aiDoodad; } soldier;
#include "Gerrit.hpp"

int main() {
    assert(waitForBalcony(soldier));
    world.loaded = &floor14;
    assert(!waitForBalcony(soldier));
    floor14.m_evict = true;
    assert(waitForBalcony(soldier));
    world.loaded = nullptr;
    auto excluded = [](auto& field, auto value) {
        auto old = field;
        field = value;
        assert(!waitForBalcony(soldier));
        field = old;
    };
    excluded(enhanced, false);
    excluded(g_bInMultiplayerMode, true);
    excluded(g_Shell.mission, 1);
    excluded(g_Shell.stage, 2);
    excluded(cls.m_name, "AlliedBuddy");
    excluded(thread.m_state, 8);
    excluded(script.m_started, false);
    excluded(soldier.m_pScriptObject, nullptr);
    excluded(soldier.m_aiDoodad.m_pFilter, nullptr);
    excluded(ai.m_moveMode, 0);
    excluded(ai.m_splinePath.m_path, nullptr);
    excluded(path.m_id, 51);
    excluded(ai.m_splinePath.m_segmentIndex, 27u);
    ai.m_splinePath.m_segmentIndex = 29;
    assert(waitForBalcony(soldier));
    floor14.m_evict = false;
    world.loaded = &floor14;
    assert(!waitForBalcony(soldier));
}
"""


class GerritTest(unittest.TestCase):
    def test_only_the_unloaded_balcony_walk_waits(self) -> None:
        check_cpp(CHECK)
