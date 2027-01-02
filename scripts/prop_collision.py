"""Refine player contacts with selected static props."""

from sources import GAME, Sources


def integrate_prop_collision(files: Sources) -> None:
    files.install(GAME, "PropCollision.hpp", "PropCollisionScene.hpp", "Chandelier.hpp", "Rubble.hpp")
    # Keep the pure vertex loop outside save pointer tracking. The game
    # module still owns the query, the loaded data and the collision.
    files.install(GAME, "RubblePatches.hpp", "RubbleStrip.hpp")
    files[GAME + "RubbleStrip.cpp"] = '#include "RubbleStrip.hpp"\n'
    files.after("game/CMakeLists.txt", "add_library(frontline_game MODULE ${FRONTLINE_GAME_SOURCES})", """
add_library(rubble_strip OBJECT "${_decomp}/src/game/RubbleStrip.cpp")
target_compile_options(rubble_strip PRIVATE -ffp-contract=off)
target_sources(frontline_game PRIVATE $<TARGET_OBJECTS:rubble_strip>)""")
    scene = GAME + "scene.cpp"
    files.before(scene, "int CScene::DetectFastCollisions(float dt) {",
                 '#include "PropCollisionScene.hpp"\n#include "Chandelier.hpp"\n')
    files.edit(scene, "if (clsn.m_fraction < b->field_0x94) {",
                "if (prop_collision::keep(clsn, *b, dt) && clsn.m_fraction < b->field_0x94) {")

    # Use the native triangle solver with vertices decoded from the live mesh.
    files.before("FrontlineDecompiled/include/game/cdbgeom.h", "    CCDBTriangle(const CDBTri&);",
                 "    CCDBTriangle() = default;\n")
    collision = GAME + "collision.cpp"
    files.before(collision, "int CCollision::Test(float& fraction) {",
                 "namespace prop_collision { int movement(CCollision&, int, bool); }\n")
    files.after(collision, "        int result = volume0->TestCollision(*volume1, *this, i == 1);", """
        if (result != CLSN_NONE && m_pNode1->AsPlayerObject())
            result = prop_collision::movement(*this, result, i == 1);""")

    # Reject only the candidate face. Other world hits, including the
    # opposite face of the same patch, still compete for nearest contact.
    cdb = GAME + "cdbobject.cpp"
    files.before(cdb, "int TestCollisionWithTriGroup(", '#include "Rubble.hpp"\n')
    files.before(cdb, "                    collision = hit;",
                 "                    if (contacts && rubble::gap(hit, t, line)) continue;\n")
