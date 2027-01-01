"""Exercise stage 2-3 chandelier contacts without requiring a campaign save."""

import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build
from sources import replace_once
from verify import verify

# The fallen object is spawned later by a script. Use the stage's actual
# template at the origin and a synthetic box with two known contact sites.
PROBE = r"""
#include "game/box.h"
#include <cstdio>

static void checkChandelier(CScene& scene) {
    CStaticObject prop;
    prop.m_pMesh = CStaticObjectFactory::GetStaticMesh(0x1943150F, -1);
    if (!prop.m_pMesh) return;
    BSClass_struct cls{};
    std::strcpy(cls.m_name, "BasicNeutralObject");
    BSObject bs{};
    bs.m_class = &cls;
    prop.m_pScriptObject = &bs;
    prop.m_tm.Ident();
    prop.Init();
    CVolBox box;
    box.m_center = CVector3(0, -1, .75f);
    box.m_axisX = CVector3(1, 0, 0);
    box.m_axisY = CVector3(0, 1, 0);
    box.m_axisZ = CVector3(0, 0, 1);
    box.m_halfSize[0] = 1.08f;
    box.m_halfSize[1] = 2;
    box.m_halfSize[2] = .75f;
    prop.m_pWorldBound = prop.m_pWorldVolume = &box;
    auto* player = scene.GetPlayer(0);
    auto& cap = player->m_worldCapsule;
    auto line = cap.m_line;
    float radius = cap.m_radius;
    cap.m_radius = .4f;
    auto walk = [&](float y, bool reverse) {
        cap.m_line.SetSE(CVector3(-1.48f, y, .4f), CVector3(-1.48f, y, 1.5f));
        CCollision c;
        c.m_pNode0 = &prop;
        c.m_pNode1 = player;
        if (reverse) c.SwapOrder();
        c.m_time = 1;
        float fraction = 1;
        int state = c.Test(fraction);
        if (state == CLSN_NONE && !c.m_numContacts) return 0;
        if (state == CLSN_TOUCHING && c.m_numContacts == 1 && c.m_pContacts->m_normal.x < 0) return 1;
        return -1;
    };
    for (int order = 0; order < 2; ++order)
        std::fprintf(stderr, "[chandelier] walk %d %d\n", walk(-1, order), walk(-.5f, order));
    // The player can touch two arms of the fixture at once. Keeping just
    // the deepest triangle lets sustained forward input slip between them.
    cap.m_line.SetSE(CVector3(-1.17f, -.72f, .59f), CVector3(-1.17f, -.72f, 1.69f));
    CCollision corner;
    corner.m_pNode0 = &prop;
    corner.m_pNode1 = player;
    int state = prop_collision::movement(corner, CLSN_PENETRATING, true);
    int retry = prop_collision::movement(corner, CLSN_PENETRATING, false);
    cap.m_line = line;
    cap.m_radius = radius;
    if (state != retry) return;
    std::fprintf(stderr, "[chandelier] corner %d %d\n", state == CLSN_TOUCHING, corner.m_numContacts >= 2);
    CProjectileBullet bullet;
    bullet.m_collisionId = 3;
    bullet.m_pFiredBy = player;
    auto shot = [&](float y) {
        bullet.m_worldFiber.Set(CVector3(-3, y, .6f), CVector3(3, y, .6f));
        CCollision c;
        c.m_pNode0 = &prop;
        c.m_pNode1 = &bullet;
        c.m_time = 1;
        float fraction = 1;
        if (c.Test(fraction) != CLSN_TOUCHING) return -1;
        return int(prop_collision::keep(c, bullet, 1));
    };
    std::fprintf(stderr, "[chandelier] shoot %d %d\n", shot(-1.5f), shot(0));
}
"""


def instrument(name: str, source: str) -> str:
    if name != "scene":
        return state_check.instrument(name, source)
    anchor = "void CScene::Update(float dt) {"
    return replace_once(
        source, anchor,
        PROBE + anchor + "\n    extern int testTick;\n    if (testTick == 80) checkChandelier(*this);",
    )


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        out = Path(temp)
        state_check.OUT = out
        module = build(out, ("Moh2", "input", "scene"), instrument)
        for enhanced in (False, True):
            state_check.run(module, "2_3", 0, enhanced=enhanced, duration=10)
            lines = (out / f"2_3-0-{int(enhanced)}.log").read_text(errors="replace").splitlines()
            actual = [row for row in lines if row.startswith("[chandelier]")]
            expected = [f"[chandelier] {kind} {int(not enhanced)} 1" for kind in ("walk", "walk", "shoot")]
            expected.insert(2, "[chandelier] corner 1 1" if enhanced else "[chandelier] corner 0 0")
            if actual != expected:
                raise ValueError(f"Unexpected chandelier contacts with {enhanced=}: {actual}")
            print("Enhanced" if enhanced else "Classic", *actual)


if __name__ == "__main__":
    main()
