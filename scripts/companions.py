"""Add Enhanced companion and patrol recovery to the private game overlay."""

from sources import GAME, Sources


def integrate_companions(files: Sources) -> None:
    files.install(GAME, "Companion.hpp", "CompanionScene.hpp", "Gerrit.hpp", "Patrol.hpp", "PatrolScene.hpp")
    soldier = GAME + "Soldier_object.cpp"
    attempt = "int CSoldierObject::AttemptUpdate(float dt) {"
    files.before(soldier, attempt, """#include "game/world_object.h"
extern "C" bool EnhancedMissionEnabled();
#include "Gerrit.hpp"

""")
    files.after(soldier, attempt, "\n    if (waitForBalcony(*this)) Halt();")
    scene = GAME + "scene.cpp"
    files.before(scene, "void CScene::Update(float dt) {",
                  '#include "CompanionScene.hpp"\n#include "PatrolScene.hpp"\n')
    files.after(scene, "        node->BeginUpdate(dt);\n    }", "\n    companion::update(*this, dt);")
    files.after(scene, "void CScene::Reset() {", "\n    companion::reset();\n    patrol::stalls = {};")
    files.after(scene, "        FEBodyUnlink(anim);",
                 "\n        if (anim == companion::tracked) companion::reset();")
    spline = GAME + "AISplinePath.cpp"
    files.after(spline, '#include "game/AISplinePath.h"', """
namespace patrol {
bool join(CAISplinePathTraversal&, CAIFilterObject&);
}""")
    files.after(spline, "        advance = CloseEnough(this, pos);", """
        if (!advance && m_state == SPLINE_ASTAR && m_segmentIndex == 0 && filter) {
            advance = patrol::join(*this, *filter);
        }""")
    files[GAME + "player.cpp"] += """
bool CompanionInput(CPlayerObject& player, CVector3& wish) {
    float x = InputValue(&player, INPUT_STRAFE) / 128.f;
    float y = -InputValue(&player, INPUT_MOVE_Y) / 128.f;
    if (x * x + y * y < .09f) return false;
    player.m_tm.TransformVector(wish, CVector3(x, y, 0));
    return wish.x * player.m_velocity.x + wish.y * player.m_velocity.y > 0.f;
}
"""
