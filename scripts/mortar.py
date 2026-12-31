"""Refine player bullet hits on static mortars before nearest-hit selection."""

from interaction import GAME


def integrate_mortar(edit, files, root):
    for name in ("Mortar.hpp", "MortarScene.hpp"):
        files[GAME + name] = (root / "apple" / name).read_text()
    scene = GAME + "scene.cpp"
    anchor = "int CScene::DetectFastCollisions(float dt) {"
    edit(scene, anchor, '#include "MortarScene.hpp"\n' + anchor)
    edit(
        scene,
        "if (clsn.m_fraction < b->field_0x94) {",
        "if (mortar::keep(clsn, *b, dt) && clsn.m_fraction < b->field_0x94) {",
    )
