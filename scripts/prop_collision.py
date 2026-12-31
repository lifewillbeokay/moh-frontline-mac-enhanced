"""Refine player bullet hits on selected static props before nearest-hit selection."""

from interaction import GAME


def integrate_prop_collision(edit, files, root):
    for name in ("PropCollision.hpp", "PropCollisionScene.hpp"):
        files[GAME + name] = (root / "apple" / name).read_text()
    scene = GAME + "scene.cpp"
    anchor = "int CScene::DetectFastCollisions(float dt) {"
    edit(scene, anchor, '#include "PropCollisionScene.hpp"\n' + anchor)
    edit(
        scene,
        "if (clsn.m_fraction < b->field_0x94) {",
        "if (prop_collision::keep(clsn, *b, dt) && clsn.m_fraction < b->field_0x94) {",
    )
