"""Check player rounds against the stage 3-1 vehicle with a disposable card."""

import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build
from sources import replace_once
from verify import verify

# The grid is relative to the car's own box. The target is just beyond
# the far side. These projectiles never enter the scene or deal damage.
PROBE = r"""
#include "game/box.h"
#include "game/sphere.h"
#include <cstdio>

static void checkVehicle(CScene& scene) {
    for (auto* car = scene.m_pFirstStatic; car; car = car->m_pNextStatic) {
        auto* bs = car->m_pScriptObject;
        if (!bs || !bs->m_class || std::strcmp(bs->m_class->m_name, "KubelwagenIdle")) continue;
        const auto* volume = car->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
        CVolBox reference;
        if (!volume || std::memcmp((const void*)volume, (const void*)&reference, sizeof(void*))) return;
        auto& box = *static_cast<const CVolBox*>(volume);
        CProjectileBullet bullet;
        bullet.m_collisionId = 3;
        bullet.m_pFiredBy = scene.GetPlayer(0);
        int reached[2] = {};
        int blocked[2] = {};
        // Three cabin gaps followed by three solid parts. Fire from both sides.
        const int sites[][2] = {{10, 30}, {14, 30}, {20, 20}, {10, 9}, {14, 14}, {30, 20}};
        for (int side = 0; side < 2; ++side) {
            for (int i = 0; i < 6; ++i) {
                const float y = box.m_halfSize[1] * ((sites[i][0] - 20) / 20.5f);
                const float z = box.m_halfSize[2] * ((sites[i][1] - 20) / 20.5f);
                auto position = [&](float distance) {
                    float x = (side ? -distance : distance) * box.m_halfSize[0];
                    auto axis = [&](float origin, float a, float b, float c) {
                        return origin + a*x + b*y + c*z;
                    };
                    return CVector3(axis(box.m_center.x, box.m_axisX.x, box.m_axisY.x, box.m_axisZ.x),
                                    axis(box.m_center.y, box.m_axisX.y, box.m_axisY.y, box.m_axisZ.y),
                                    axis(box.m_center.z, box.m_axisX.z, box.m_axisY.z, box.m_axisZ.z));
                };
                bullet.m_worldFiber.Set(position(-1.5f), position(1.5f));
                CCollision contact, behind;
                contact.m_pNode0 = car;
                contact.m_pNode1 = &bullet;
                contact.m_time = 1;
                float fraction = 1;
                CVolSphere target(position(1.3f), .05f);
                if (contact.Test(fraction) != CLSN_TOUCHING ||
                    target.TestCollision(bullet.m_worldFiber, behind, true) != CLSN_TOUCHING) return;
                bool keep = prop_collision::keep(contact, bullet, 1);
                if (keep && contact.m_fraction < behind.m_fraction)
                    ++blocked[i / 3];
                else
                    ++reached[i / 3];
            }
        }
        std::fprintf(stderr, "[vehicle] cabin %d %d body %d %d\n",
                     reached[0], blocked[0], reached[1], blocked[1]);
        return;
    }
}
"""


def instrument(name: str, source: str) -> str:
    if name != "scene":
        return state_check.instrument(name, source)
    anchor = "void CScene::Update(float dt) {"
    return replace_once(
        source, anchor,
        PROBE + anchor + "\n    extern int testTick;\n    if (testTick == 80) checkVehicle(*this);",
    )


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        out = Path(temp)
        state_check.OUT = out
        module = build(out, ("Moh2", "input", "scene"), instrument)
        for enhanced in (False, True):
            state_check.run(module, "3_1", 0, enhanced=enhanced, duration=11)
            lines = (out / f"3_1-0-{int(enhanced)}.log").read_text(errors="replace").splitlines()
            actual = [row for row in lines if row.startswith("[vehicle]")]
            expected = "6 0" if enhanced else "0 6"
            if actual != [f"[vehicle] cabin {expected} body 0 6"]:
                raise ValueError(f"Unexpected vehicle results with {enhanced=}: {actual}")
            print("Enhanced" if enhanced else "Classic", actual[0])


if __name__ == "__main__":
    main()
