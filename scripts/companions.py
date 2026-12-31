"""Add Enhanced companion and train patrol recovery to the private game overlay."""

from interaction import GAME


def integrate_companions(edit, files, root):
    for name in ("Companion.hpp", "CompanionScene.hpp", "Patrol.hpp", "PatrolScene.hpp"):
        files[GAME + name] = (root / "apple" / name).read_text()
    scene = GAME + "scene.cpp"
    anchor = "void CScene::Update(float dt) {"
    edit(scene, anchor, '#include "CompanionScene.hpp"\n#include "PatrolScene.hpp"\n' + anchor)
    anchor = "        node->BeginUpdate(dt);\n    }"
    edit(scene, anchor, anchor + "\n    companion::update(*this, dt);")
    anchor = "void CScene::Reset() {"
    edit(scene, anchor, anchor + "\n    companion::reset();\n    patrol::stall = {};")
    anchor = "        FEBodyUnlink(anim);"
    edit(scene, anchor, anchor + "\n        if (anim == companion::tracked) companion::reset();")
    spline = GAME + "AISplinePath.cpp"
    anchor = '#include "game/AISplinePath.h"'
    edit(spline, anchor, anchor + """
namespace patrol {
bool join(CAISplinePathTraversal&, CAIFilterObject&);
}""")
    anchor = "        advance = CloseEnough(this, pos);"
    edit(spline, anchor, anchor + """
        if (!advance && m_state == SPLINE_ASTAR && m_segmentIndex == 0 && filter &&
            m_path && m_path->m_id == 77) {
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
