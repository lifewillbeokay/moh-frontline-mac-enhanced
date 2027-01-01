"""Turn during simultaneous game-bank sounds and check both headphone paths."""

from __future__ import annotations

import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build
from sources import replace_once
from verify import verify

SCENE = r"""
#include "ea/snd/CameraAudio.hpp"
#include "ea/snd/sndi.h"
#include "game/AIObject.h"
#include "game/AIDoodad.h"
#include "game/mainloop.h"
#include "game/weaponfactory.h"
extern void BankPosition(int, u16);
extern int testTick;

static void TestSources() {
    if (testTick != 180 && testTick != 260 && testTick != 340) return;
    auto* p = g_scene.GetPlayer(0);
    ISceneNode* holder = nullptr;
    for (auto* a = CAIObject::GetGlobalListStart(); a && !holder; a = a->m_pNext) {
        if (a->IsPlayer() || !a->m_pFilter || !a->m_pFilter->m_pDoodad) continue;
        auto* node = a->m_pFilter->m_pDoodad->GetSceneNode();
        if (node && node->AsSoldierObject()) holder = node;
    }
    if (!p || !holder) return;
    static CVector3 muzzle, speaker;
    if (testTick == 180) {
        p->m_tm.TransformPoint(muzzle, CVector3(0, 30, 0));
        p->m_tm.TransformPoint(speaker, CVector3(30, 0, 0));
        muzzle.z = speaker.z = p->m_camera.m_localToWorld.m[3][2];
    }
    auto* gun = g_WeaponFactory.CreateWeapon((EWeaponTypes)12, holder, 5);
    gun->m_aimOrigin = muzzle;
    gun->m_aimDir = CVector3(0.6f, 0, -0.8f);
    gun->Shoot((EWeaponShootType)WEAPON_SHOOT_ONCE, 1.f, -1.f);
    gun->Update(1.f, false);
    g_WeaponFactory.DestroyWeapon(gun);
    if (testTick == 180) {
        CVector3 wall;
        p->m_tm.TransformPoint(wall, CVector3(-5, 5, 0));
        wall.z = muzzle.z;
        PlayImpactSound(15, 1, wall, false);
        // A simultaneous source on the software mixer.
        SNDPLAYOPTS opts;
        SNDplaysetdef(&opts);
        opts.azimuth = 16384;
        int handle = SNDBANK_play(6, 50, &opts);
        int voice = handle < 0 ? -1 : SNDVOICEI_get(handle);
        if (voice < 0) return;
        auto id = mixer::worldAudio.store(0, handle, SoundOrigin(speaker));
        BankPosition(voice, id);
        mixer::worldAudio.release(id, handle);
        fprintf(stderr, "[line] %d\n", handle);
    }
}
"""

INPUT = """
        extern int testTick;
        if (!dev && testTick > 0) {
            s_native[dev] = {};
            if (testTick < 135 && testTick % 15 == 0 && g_Pause.field_0x88 == 3)
                s_native[dev].pressed = NATIVE_ACTION_MENU_A;
            if (testTick >= 183 && testTick < 213) s_native[dev].lookRight = 0.05235988f;
            if (testTick >= 263 && testTick < 293) s_native[dev].lookRight = -0.05235988f;
            if (testTick >= 303 && testTick < 323) s_native[dev].lookUp = 0.02617994f;
        }
"""

TRACE = r"""
        if (testTick >= 180 && testTick <= 380 && ax && ax->pb.state) {
            const char* tag = nullptr;
            if (v->bank == 1 && v->patch == 9) tag = "[ax]";
            if (v->bank == 2 && v->patch == 105) tag = "[impact]";
            if (tag) fprintf(stderr, "%s %d %d %d %d\n", tag, testTick, v->handle, angle,
                             height == mixer::levelSource ? 0 : height);
        }
"""

SOFTWARE = r"""
        if (testTick >= 180 && testTick < 240 && softwareBlock.any)
            for (int i = 0; i < mixer::SoftwareBlock::slots; ++i) {
                const auto& line = softwareBlock.voices[i];
                if (line.placed)
                    fprintf(stderr, "[sw] %d %d %d %d\n", testTick, sources[i].handle,
                            line.angle, line.height);
            }
"""


def instrument(name: str, source: str) -> str:
    if name == "ea/snd/snddrv.c":
        header = (Path(__file__).resolve().parents[1] / "apple/BankPosition.hpp").read_text()
        source = replace_once(source, '#include "ea/snd/BankPosition.hpp"', header)
        anchor = "        EnhancedElevation(ax, height == mixer::levelSource ? 0 : height);"
        source = replace_once(source, anchor, anchor + TRACE)
        anchor = "            EnhancedSoftwareMix(&softwareBlock, bufs);"
        return '#include <cstdio>\nextern int testTick;\n' + replace_once(source, anchor, anchor + SOFTWARE)
    source = state_check.instrument(name, source)
    if name == "input":
        return replace_once(source, state_check.INPUT, INPUT)
    source = replace_once(source, "static void TestPlayer()", SCENE + "static void TestPlayer()")
    return replace_once(source, "    TestPlayer();", "    TestPlayer();\n    TestSources();")


Direction = tuple[int, int, float, float]


def check(rows: list[str]) -> None:
    def route(tag: str, start: int, end: int, handle: int | None = None) -> list[Direction]:
        samples = [tuple(map(int, r.split()[1:])) for r in rows if r.startswith(tag)]
        return [(t, h, ((a + 32768) % 65536 - 32768) * 360 / 65536, e / 100)
                for t, h, a, e in samples if start <= t <= end and (handle is None or h == handle)]

    def sweep(samples: list[Direction], start: int, end: int, label: str) -> None:
        if (len({r[1] for r in samples}) != 1 or len({r[2] for r in samples}) < 25 or
                abs(samples[0][2] - start) > 1 or abs(samples[-1][2] - end) > 1 or
                any(abs(r[3]) > 0.1 for r in samples)):
            raise ValueError(f"{label} did not track the turn {samples[:2]} ... {samples[-2:]}")
        print(f"{label} tracked {start}° to {end}° without restarting")

    sweep(route("[ax]", 181, 225), 0, -90, "Rifle")
    sweep(route("[ax]", 261, 300), -90, 0, "Return")
    sweep(route("[impact]", 181, 220), -45, -135, "Impact")
    line, = [int(r.split()[1]) for r in rows if r.startswith("[line]")]
    sweep(route("[sw]", 181, 225, line), 90, 0, "Dialogue")
    falling = route("[ax]", 301, 313)
    if not falling or min(r[3] for r in falling) > -10 or abs(falling[0][3]) > .1:
        raise ValueError("Already-playing source did not follow pitch")
    raised = route("[ax]", 345, 370)
    if not raised or any(abs(r[3] + 30) > .1 or abs(r[2]) > .1 for r in raised):
        raise ValueError(f"Expected a level muzzle 30° below the camera {raised[:3]}")


if __name__ == "__main__":
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        state_check.OUT = Path(directory)
        module = build(state_check.OUT, ("input", "Moh2", "ea/snd/snddrv.c"), instrument)
        traces = []
        for spatial in (True, False):
            traces.append(state_check.run(module, "1_4", 0, spatial=spatial, duration=15))
            if spatial:
                log = state_check.OUT / "1_4-0-1-spatial.log"
                check(log.read_text(errors="replace").splitlines())
        if len(traces[0]) < 500 or traces[0][:500] != traces[1][:500]:
            raise ValueError("Gameplay diverged during the turn")
        print("Camera pitch verified. 500 matching player updates.")
