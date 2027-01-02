"""Exercise the Arnhem rubble against the prepared disc, without a campaign save."""

import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build, run_probe
from sources import replace_once
from verify import verify

PROBE = r"""
#include "game/surfacetype.h"
#include <cstdio>

static void checkRubble(CScene& scene, int tick) {
    auto* world = scene.m_world;
    // Request only the two test compartments in this disposable run.
    if (tick == 80) world->Acquire({6, 7, 6, 7}, false);
    if (tick < 81 || !world->GetCompartment(6) || !world->GetCompartment(7)) return;
    static bool done = false;
    if (done) return;
    done = true;
    CProjectileBullet bullet;
    // Trace a player round, continuing just beyond shoot-through surfaces
    // without spawning effects or calling any mission callbacks.
    const CVector3 eye(-176.835236f, 53.608513f, 1.600827f);
    auto cast = [&](CVector3 end, int id, ISceneNode* owner, bool reverse) {
        bullet.m_collisionId = id;
        bullet.m_pFiredBy = owner;
        CVector3 start = eye;
        for (int pass = 0; pass < 6; ++pass) {
            bullet.m_worldFiber.Set(start, end);
            CCollision c;
            c.m_pNode0 = world;
            c.m_pNode1 = &bullet;
            if (reverse) c.SwapOrder();
            c.m_time = 1;
            float f = 1;
            if (c.Test(f) == CLSN_NONE) return 0.f;
            if (!c.m_pContacts || !c.m_pContacts->m_pPoly) return -1.f;
            auto& p = c.m_pContacts->m_point;
            auto surface = c.m_pContacts->m_pPoly->m_surfaceType;
            if (surface < 0 || !CSurfaceType::IsShootThru(surface)) {
                float x = p.x - eye.x, y = p.y - eye.y, z = p.z - eye.z;
                return std::sqrt(x*x + y*y + z*z);
            }
            start = CVector3(p.x + (end.x - eye.x) / 12000, p.y + (end.y - eye.y) / 12000,
                             p.z + (end.z - eye.z) / 12000);
        }
        return -1.f;
    };
    auto* player = scene.GetPlayer(0);
    auto test = [&](const char* name, CVector3 end) {
        std::fprintf(stderr, "[rubble] %s %.5f %.5f %.5f %.5f %.5f\n", name,
            cast(end, 3, player, false), cast(end, 3, player, true),
            cast(end, 3, world, false), cast(end, 4, world, false), cast(end, 9, player, false));
    };
    test("brick", {-173.959084f, 64.496971f, -2.542751f});
    test("brick-low", {-173.983832f, 64.403279f, -2.797188f});
    test("neighbor", {-172.958770f, 64.290013f, -2.256446f});
    test("concrete", {-186.592190f, 46.851606f, -.172886f});
    test("concrete-low", {-186.550675f, 46.880356f, -.482951f});
    test("wall", {-188.661920f, 52.197542f, .138395f});
    // Short segments end between the two faces and just behind them.
    test("enter", {-176.4579804f, 55.0367156f, 1.0573279f});
    test("exit", {-176.4493519f, 55.0693809f, 1.0448971f});
    std::fprintf(stderr, "[rubble] done\n");
}
"""


def instrument(name: str, source: str) -> str:
    if name != "scene":
        return state_check.instrument(name, source)
    anchor = "void CScene::Update(float dt) {"
    return replace_once(source, anchor, PROBE + anchor + """
    extern int testTick;
    checkRubble(*this, testTick);""")


# Metres to the first blocking contact. Zero means no contact in the segment.
EXPECTED = {
    "brick": (1.56720, 4.35945),
    "brick-low": (1.58080, 1.58080),
    "neighbor": (1.48179, 1.48179),
    "concrete": (5.80714, 7.45876),
    "concrete-low": (5.83195, 5.83195),
    "wall": (8.72249, 8.72249),
    "enter": (1.56720, 0),
    "exit": (1.56720, 0),
}


def validate(log: str, enhanced: bool) -> None:
    rows = [line.split()[1:] for line in log.splitlines() if line.startswith("[rubble] ")]
    if [row[0] for row in rows] != [*EXPECTED, "done"]:
        raise ValueError(f"Incomplete rubble probe {rows}")
    for name, *values in rows[:-1]:
        original, corrected = EXPECTED[name]
        player = corrected if enhanced else original
        expected = [player, player, original, original, original]
        for value, target in zip(values, expected, strict=True):
            if not abs(float(value) - target) < .001:
                raise ValueError(f"{name} {enhanced=} expected {expected}, got {values}")


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        out = Path(temp)
        module = build(out, ("Moh2", "input", "scene"), instrument)
        for enhanced in (False, True):
            log = run_probe(module, out / f"{enhanced}.log", 12, timeout=40,
                            until=lambda s: "[rubble] done" in s,
                            options=dict(PROBE_MAP="3_3", PROBE_LOADS=0, FE_MISSION=int(enhanced) or None))
            validate(log, enhanced)
            print("Enhanced" if enhanced else "Classic", "rubble checks passed")


if __name__ == "__main__":
    main()
