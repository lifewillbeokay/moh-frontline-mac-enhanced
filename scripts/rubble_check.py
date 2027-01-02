"""Exercise campaign rubble against the prepared disc, without a campaign save."""

import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build, run_probe
from rubble_cases import OPENINGS, ZONES, Point, Shot
from sources import replace_once
from verify import verify

PROBE = r"""
#include "game/ShellMenu.h"
#include "game/surfacetype.h"
#include <cstdio>
#include <cstdlib>

static void checkRubble(CScene& scene, int tick) {
    auto* world = scene.m_world;
    int zone = std::atoi(std::getenv("RUBBLE_ZONE"));
    int room = std::atoi(std::getenv("RUBBLE_ROOM"));
    if (tick == 80) world->Acquire({room, room+1, room+2, room+3}, false);
    if (tick <= 80) return;
    for (int i = room; i < room+4; ++i) if (!world->GetCompartment(i)) return;
    static bool done = false;
    if (done) return;
    done = true;
    CProjectileBullet bullet;
    // Trace a player round, continuing just beyond shoot-through surfaces
    // without spawning effects or calling any mission callbacks.
    CVector3 eye(-176.835236f, 53.608513f, 1.600827f);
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
        bool multiplayer = g_bInMultiplayerMode;
        g_bInMultiplayerMode = true;
        float multi = cast(end, 3, player, false);
        g_bInMultiplayerMode = multiplayer;
        std::fprintf(stderr, "[rubble] %s %.5f %.5f %.5f %.5f %.5f %.5f\n", name,
            cast(end, 3, player, false), cast(end, 3, player, true),
            cast(end, 3, world, false), cast(end, 4, world, false), cast(end, 9, player, false), multi);
    };
    if (zone == 4) {
        test("brick", {-173.959084f, 64.496971f, -2.542751f});
        test("brick-low", {-173.983832f, 64.403279f, -2.797188f});
        test("neighbor", {-172.958770f, 64.290013f, -2.256446f});
        test("concrete", {-186.592190f, 46.851606f, -.172886f});
        test("concrete-low", {-186.550675f, 46.880356f, -.482951f});
        test("wall", {-188.661920f, 52.197542f, .138395f});
        // Short segments end between the two faces and just behind them.
        test("enter", {-176.4579804f, 55.0367156f, 1.0573279f});
        test("exit", {-176.4493519f, 55.0693809f, 1.0448971f});
        // Ground is 26 cm past the front face but only 24.8 cm past the rear.
        eye = {-201.173782f, 65.7044144f, 1.5999999f};
        test("narrow", {-192.895248f, 65.2654495f, -4.41556549f});
    }
    auto aim = [&](const char* name, CVector3 end) {
        test(name, end);
        if (!std::getenv("FE_MISSION")) return;
        // Compare each angle with an unmodified round along the same path.
        const CVector3 from = eye;
        int index = 0;
        auto sample = [&](CVector3 start, CVector3 to) {
            eye = start;
            std::fprintf(stderr, "[angle] %s %d %.6f %.6f %.6f\n", name, ++index,
                         cast(to, 3, world, false), cast(to, 3, player, false), cast(to, 3, player, true));
        };
        float x = end.x-from.x, y = end.y-from.y, z = end.z-from.z;
        // 80 horizontal and vertical aim offsets, 12 displaced eyes and 7 reverse shots.
        constexpr float offsets[] = {-.1f, -.0524f, -.01745f, -.00436f, 0.f, .00436f, .01745f, .0524f, .1f};
        for (float a : offsets)
            for (float b : offsets)
                if (a || b) sample(from, {end.x+a*y, end.y-a*x, end.z+b*10});
        for (float a : {-.06f, -.02f, .02f, .06f})
            for (float b : {-.25f, 0.f, .25f})
                sample({from.x+a*y, from.y-a*x, from.z+b}, end);
        for (float r : {.11f, .23f, .38f, .5f, .68f, .8f, 1.f})
            sample({from.x+r*x, from.y+r*y, from.z+r*z}, from);
        eye = from;
    };
    // CAMPAIGN
    std::fprintf(stderr, "[rubble] done\n");
}
"""


def point(v: Point) -> str:
    return "{" + ", ".join(f"{x:.9f}f" for x in v) + "}"


def campaign() -> str:
    lines = []
    for zone, (_, _, shots) in enumerate(ZONES):
        lines.append(f"    if (zone == {zone}) {{")
        for shot in shots:
            lines.append(f"        eye = {point(shot.eye)};")
            lines.append(f'        aim("{shot.name}", {point(shot.edge)});')
            lines.append(f'        aim("{shot.name}-solid", {point(shot.solid)});')
        lines.append("    }")
    return "\n".join(lines)


def instrument(name: str, source: str) -> str:
    if name != "scene":
        return state_check.instrument(name, source)
    anchor = "void CScene::Update(float dt) {"
    probe = replace_once(PROBE, "    // CAMPAIGN", campaign())
    return replace_once(source, anchor, probe + anchor + """
    extern int testTick;
    checkRubble(*this, testTick);""")


# Metres to the first blocking contact. Zero means no contact in the segment.
ARNHEM: dict[str, tuple[float, float]] = {
    "brick": (1.56720, 4.35945),
    "brick-low": (1.58080, 1.58080),
    "neighbor": (1.48179, 1.48179),
    "concrete": (5.80714, 7.45876),
    "concrete-low": (5.83195, 5.83195),
    "wall": (8.72249, 8.72249),
    "enter": (1.56720, 0),
    "exit": (1.56720, 0),
    "narrow": (2.15227, 2.15227),
}


def check_angles(log: str, shots: list[Shot]) -> None:
    rows = (line.split()[1:] for line in log.splitlines() if line.startswith("[angle] "))
    names = (name for shot in shots for name in (shot.name, shot.name + "-solid"))
    cases = ((name, i) for name in names for i in range(1, 100))
    for (name, i), row in zip(cases, rows, strict=True):
        if row[:2] != [name, str(i)]:
            raise ValueError(f"Missing shot {name} angle {i}")
        original, hit, reverse = map(float, row[2:])
        expected = .25 < hit - original < 4.7 if i in OPENINGS.get(name, ()) else hit == original
        if original < 0 or not expected or hit != reverse:
            raise ValueError(f"Unexpected angle result {row}")


def validate(log: str, enhanced: bool, zone: int, shots: list[Shot]) -> None:
    if enhanced:
        check_angles(log, shots)
    distances = ARNHEM.copy() if zone == 4 else {}
    for shot in shots:
        distances[shot.name] = (shot.original, shot.enhanced)
        distances[shot.name + "-solid"] = (shot.cover, shot.cover)
    rows = [line.split()[1:] for line in log.splitlines() if line.startswith("[rubble] ")]
    if [row[0] for row in rows] != [*distances, "done"]:
        raise ValueError(f"Incomplete rubble probe {rows}")
    for name, *values in rows[:-1]:
        original, corrected = distances[name]
        player = corrected if enhanced else original
        expected = [player, player, original, original, original, original]
        for value, target in zip(values, expected, strict=True):
            if not abs(float(value) - target) < .001:
                raise ValueError(f"{name} {enhanced=} expected {expected}, got {values}")


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        out = Path(temp)
        module = build(out, ("Moh2", "input", "scene"), instrument)
        for zone, (stage, room, shots) in enumerate(ZONES):
            for enhanced in (False, True):
                log = run_probe(module, out / f"{zone}-{enhanced}.log", 35, timeout=75,
                                until=lambda s: "[rubble] done" in s,
                                options=dict(PROBE_MAP=stage, PROBE_LOADS=0, FE_MISSION=int(enhanced) or None,
                                             RUBBLE_ZONE=zone, RUBBLE_ROOM=room))
                validate(log, enhanced, zone, shots)
                print(stage, room, "Enhanced" if enhanced else "Classic", "rubble checks passed")


if __name__ == "__main__":
    main()
