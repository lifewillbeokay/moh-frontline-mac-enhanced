"""Refine player bullet hits on selected static props before nearest-hit selection."""

from sources import GAME, Sources


def integrate_prop_collision(files: Sources) -> None:
    files.install(GAME, "PropCollision.hpp", "PropCollisionScene.hpp")
    scene = GAME + "scene.cpp"
    files.before(scene, "int CScene::DetectFastCollisions(float dt) {", '#include "PropCollisionScene.hpp"\n')
    files.edit(scene, "if (clsn.m_fraction < b->field_0x94) {",
                "if (prop_collision::keep(clsn, *b, dt) && clsn.m_fraction < b->field_0x94) {")
