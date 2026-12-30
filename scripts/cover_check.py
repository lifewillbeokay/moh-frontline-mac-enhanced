"""Exercise the real collision routines and Metal samplers on an owned disc.

The extra queries use private shapes and a virtual muzzle in Seaside Stowaway.
Neither app contains this test code. Run after scripts/build.sh.
"""

import os
import shlex
import subprocess
import tempfile
from pathlib import Path

from overlay import replace_once
from smoke import DISC, ROOT, RUNNER, validate_filter
from verify import verify

MAC = ROOT / "mac"

FIXTURE = r"""
#include "game/cdbobject.h"
#include "game/cdb.h"
#include "game/box.h"
#include <stdio.h>

// Isolated collision shapes, never put in the level.
static void ReviewRound(CProjectileBullet& bullet) {
    CVolBox box;
    box.m_axisX = CVector3(1, 0, 0);
    box.m_axisY = CVector3(0, 1, 0);
    box.m_axisZ = CVector3(0, 0, 1);
    box.m_halfSize[0] = 0.04f;
    box.m_halfSize[1] = box.m_halfSize[2] = 1;
    box.m_center = CVector3(0.5f, 0, 1.4f);
    CStaticObject door;
    door.m_collisionId = 8;
    door.m_pWorldVolume = &box;
    CVector3 center(0, 0, 0);
    for (int mode = 0; mode < 5; mode++) {
        box.m_center.y = mode == 1 ? 3.f : 0.f;
        door.m_flags = mode == 2 ? 1 : 0;
        door.m_collisionId = mode == 3 ? 9 : 8;
        box.m_center.z = mode == 4 ? 0.f : 1.4f;
        CVector3 muzzle(1, 0, 1.4f);
        if (bullet.m_checkCover)
            cover::retract(center, muzzle, [&](const auto& a, const auto& b, float length) {
                return cover::obstruction(a, b, length, nullptr, &door);
            });
        CCollision hit;
        const bool touched =
            box.TestCollision(CVolFiber(muzzle, CVector3(3, 0, 1.4f)), hit, true) == CLSN_TOUCHING;
        fprintf(stderr, "[door] mode=%d x=%.4f hit=%d\n", mode, muzzle.x, touched);
    }
    door.m_pWorldVolume = nullptr;
    // Use one real loaded, solid face. Position a *virtual* rifle across it.
    // Keep the live shot and all scene nodes untouched.
    CWorldObject* world = g_scene.m_world;
    CVector3 eye;
    g_scene.GetPlayer(0)->GetPosition(eye);
    eye.z += 1.4f;
    for (int i = 0; world && i < 72; ++i) {
        const float dx = cosf(i * 0.08726646f), dy = sinf(i * 0.08726646f);
        auto along = [&](float d) { return CVector3(eye.x + d * dx, eye.y + d * dy, eye.z); };
        const float d = 20.f * cover::worldHit(*world, eye, along(20.f), 20.f);
        if (!(d > 0.6f && d < 20.f))
            continue;
        auto origin = along(d + 0.1f);
        auto target = along(d + 0.4f);
        if (cover::worldHit(*world, origin, target, 0.3f) <= 1.f)
            continue;
        if (bullet.m_checkCover)
            cover::retract(along(d - 0.5f), origin, [&](const auto& a, const auto& b, float len) {
                return cover::obstruction(a, b, len, world, nullptr);
            });
        const bool blocked = cover::worldHit(*world, origin, target, 0.5f) <= 1.f;
        fprintf(stderr, "[wall] hit=%d\n", blocked);
        break;
    }
    auto* verts = new CDBVector[3];
    verts[0] = {1, -2, -2};
    verts[1] = {1, 2, -2};
    verts[2] = {1, 0, 2};
    auto* tri = new CDBTri{};
    for (int i = 0; i < 3; i++)
        tri->m_verts[i] = &verts[i];
    tri->m_texSwap = -1;
    CDBTriGroup group{};
    group.m_normal[0] = 1;
    group.m_d = 1;
    group.m_count = -1;
    group.m_tris[0] = tri;
    auto blocked = [&](float x, float y, float z, bool reverse) {
        CCollision hit;
        hit.m_flags |= CLSN_FLAG_NEAREST;
        if (reverse)
            hit.m_pNode1 = &bullet;
        else
            hit.m_pNode0 = &bullet;
        CLine3 segment(CVector3(x, 0, z), CVector3(y, 0, z));
        return TestCollisionWithTriGroup(group, segment, hit, true) == CLSN_TOUCHING;
    };
    fprintf(stderr, "[plane] tag=%d cross=%d end=%d start=%d miss=%d parallel=%d\n",
            bullet.m_checkCover, blocked(0, 2, 0, false), blocked(0, 1, 0, false),
            blocked(1, 2, 0, true), blocked(0, 1, 4, true), blocked(1, 1, 0, false));
    delete tri;
    delete[] verts;
}
"""

OBSERVE = r"""
        if (m_clsnId == 4 && bullet->AsProjectile() && m_pHolder->AsSoldierObject()) {
            static bool done;
            fprintf(stderr, "[probe] checked=%d moved=%d\n", checkCover,
                    launch.x != m_aimOrigin.x || launch.y != m_aimOrigin.y);
            if (!done && (checkCover || !EnhancedCover())) {
                done = true;
                ReviewRound(*bullet->AsProjectile());
            }
        }
"""


def instrument(name, source):
    if name == "weapon":
        start = "void CWeapon::FireBullet() {"
        source = replace_once(source, start, FIXTURE + start)
        anchor = "        if (m_pProperties->m_isProjectile == 0) {"
        return replace_once(source, anchor, OBSERVE + anchor)
    # Use the headless stage selector, a fixed seed and equal simulation steps.
    source = replace_once(
        source, "g_Shell.Set_currentMission(6);", "g_Shell.Set_currentMission(1);"
    )
    source = replace_once(
        source, "g_Shell.Set_currentStage(2);", "g_Shell.Set_currentStage(1);"
    )
    source = replace_once(
        source, "MathFunSRandom(OSGetTick());", "MathFunSRandom(12345);"
    )
    start = "static void GameLoop() {\n    float dt = GetFrameDelta();"
    return replace_once(source, start, start + "\n    dt = 1.0f;")


def build(directory):
    commands = subprocess.check_output(
        ["ninja", "-C", MAC, "-t", "commands", "game/FrontlineGame.so"], text=True
    ).splitlines()
    link = shlex.split(commands[-1].split(" && ")[1])
    module = directory / "review.so"
    link[link.index("-o") + 1] = str(module)
    for name in ("weapon", "Moh2"):
        cmd = shlex.split(
            next(c for c in commands if c.endswith("/src/game/" + name + ".cpp"))
        )
        original = Path(cmd[-1])
        probe = directory / original.name
        probe.write_text(instrument(name, original.read_text()))
        obj = probe.with_suffix(".o")
        link[link.index(cmd[cmd.index("-o") + 1])] = str(obj)
        subprocess.run(
            cmd[: cmd.index("-MD")] + ["-I", original.parent, "-o", obj, "-c", probe],
            cwd=MAC,
            check=True,
        )
    subprocess.run(link, cwd=MAC, check=True)
    subprocess.run(["codesign", "-s", "-", "--force", module], check=True)
    return module


def validate(log, enabled, af):
    tag = int(enabled)
    door = "0.4400" if enabled else "1.0000"
    expected = [
        f"[probe] checked={tag} moved=",
        f"[door] mode=0 x={door} hit={tag}",
        *(f"[door] mode={i} x=1.0000 hit=0" for i in range(1, 5)),
        f"[plane] tag={tag} cross=1 end={tag} start={tag} miss=0 parallel=0",
        f"[wall] hit={tag}",
        "[check] player shot",
        "[check] classic=1 scale=1 aa=1 frame=720x448",
    ]
    for item in expected:
        if item not in log:
            raise ValueError(f"Missing result {item}")
    validate_filter(log, af)
    if not enabled and (
        "[probe] checked=1" in log or "[probe] checked=0 moved=1" in log
    ):
        raise ValueError("Control modified a round")
    return log.count("[probe] checked=1"), log.count("[probe] checked=1 moved=1")


def main():
    verify(DISC)
    inputs = ",".join(f"{n}:A" for n in range(7, 34, 3))
    inputs += ",46:@FORWARD+3,53:@FORWARD+3,61:@FORWARD+3,64.5:@LOOKLEFT+1.57,66.4:@FORWARD+4,73:@FIRE+0.4"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        module = build(Path(tmp))
        for enabled, af in ((False, 1), (True, 16)):
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith(("FE_", "FRONTLINE_"))
            }
            with tempfile.TemporaryDirectory(dir=tmp) as card:
                env.update(
                    FRONTLINE_GAME_IMAGE=str(module),
                    FRONTLINE_CARD_A=card,
                    FRONTLINE_MODE="classic",
                    FRONTLINE_RENDERER="modern",
                    FRONTLINE_RESOLUTION="480",
                    FRONTLINE_MSAA="1",
                    FRONTLINE_WIDESCREEN="16:10",
                    FE_SMOKE="1",
                    FE_BENCHMARK="1",
                    FE_SECOND_STAGE="1",
                    FE_COVER=str(int(enabled)),
                    FE_ANISOTROPY=str(af),
                )
                log = subprocess.check_output(
                    [RUNNER, DISC, "85", "-", inputs],
                    env=env,
                    stderr=subprocess.STDOUT,
                    timeout=165,
                    text=True,
                    errors="replace",
                )
            checked, moved = validate(log, enabled, af)
            print(
                f"Passed cover={enabled} filter={af} checked={checked} retracted={moved}",
                flush=True,
            )


if __name__ == "__main__":
    main()
