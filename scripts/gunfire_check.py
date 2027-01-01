"""Exercise a soldier's Kar98 through the game's event bank and sound driver."""

import re
import tempfile
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build
from sources import replace_once
from verify import verify

# The disposable module supplies a virtual muzzle. Leave the actors, spread,
# collision code and the game's own weapon event processing in place.
FIXTURE = r"""
#include "game/AIObject.h"
#include "game/AIDoodad.h"
#include "game/mainloop.h"
#include "game/weaponfactory.h"
extern int testTick;
static void TestGunfire() {
    if (testTick < 180 || testTick > 540 || (testTick - 180) % 40) return;
    auto* player = g_scene.GetPlayer(0);
    const int index = (testTick - 180) / 40;
    ISceneNode* holder = nullptr;
    for (auto* a = CAIObject::GetGlobalListStart(); a && !holder; a = a->m_pNext) {
        if (a->IsPlayer() || !a->m_pFilter || !a->m_pFilter->m_pDoodad) continue;
        auto* node = a->m_pFilter->m_pDoodad->GetSceneNode();
        if (node && node->AsSoldierObject()) holder = node;
    }
    if (!player || !holder) return;
    // The final two shots test an off-center first-person muzzle and Mono.
    if (index == 8) holder = player;
    if (index == 9) {
        g_Shell.m_soundMode = 2;
        SoundSetMode((ESoundMode)SOUNDMODE_MONO);
    }
    auto* gun = g_WeaponFactory.CreateWeapon((EWeaponTypes)12, holder, 5);
    const float angle = (index < 8 ? index : 2) * 0.7853981634f;
    player->m_tm.TransformPoint(gun->m_aimOrigin,
        CVector3(65.f * sinf(angle), 65.f * cosf(angle), 8.f));
    const float heights[] = {0, 7, -7, 45, -45, 30, -30, 15, 45, -45};
    gun->m_aimOrigin.z = player->m_camera.m_localToWorld.m[3][2]
                       + 65.f * tanf(heights[index] * 0.01745329252f);
    gun->m_aimDir = CVector3(0.6f, 0.f, -0.8f);
    gun->Shoot((EWeaponShootType)WEAPON_SHOOT_ONCE, 1.f, -1.f);
    gun->Update(1.f, false);
    g_WeaponFactory.DestroyWeapon(gun);
}
"""

EVENT = r"""
        CVector3 velocity;
        bullet->GetVelocity(velocity);
        fprintf(stderr, "[round] %d %a %a %a %d %d %d %d %d\n", testTick, velocity.x,
                velocity.y, velocity.z, sound[1], sound[4], sound[5], sound[6], sound[7]);
"""

VOICE = r"""
        if (v->bank == 1 && v->patch == 9)
            fprintf(stderr, "[rifle] %d %d %d %d\n", testTick, v->azimuth, placed, v->vol);
"""


def instrument(name: str, source: str) -> str:
    if name == "weapon":
        anchor = "        int stop = 9;"
        return '#include <stdio.h>\nextern int testTick;\n' + replace_once(source, anchor, EVENT + anchor)
    if name == "ea/snd/snddrv.c":
        header = Path(__file__).resolve().parents[1] / "apple/BankPosition.hpp"
        source = replace_once(source, '#include "ea/snd/BankPosition.hpp"', header.read_text())
        elevation = "        EnhancedElevation(ax, height == mixer::levelSource ? 0 : height);"
        source = replace_once(source, elevation, elevation + r"""
    if (v->bank == 1 && v->patch == 9 && snddrv.voices[v->chanVoice[0]].axvpb)
        fprintf(stderr, "[height] %d %d\n", v->handle, height == mixer::levelSource ? 0 : height);
""")
        anchor = "\n        EnhancedDirection(snddrv.voices[v->chanVoice[0]].axvpb, v->azimuth, placed);"
        return '#include <stdio.h>\nextern int testTick;\n' + replace_once(source, anchor, anchor + VOICE)
    source = state_check.instrument(name, source)
    if name == "input":
        return replace_once(source, state_check.INPUT, """
        extern int testTick;
        if (!dev && testTick > 0) {
            s_native[dev] = {};
            if (testTick < 135 && testTick % 15 == 0 && g_Pause.field_0x88 == 3)
                s_native[dev].pressed = NATIVE_ACTION_MENU_A;
        }
""")
    source = replace_once(source, "static void TestPlayer()", FIXTURE + "static void TestPlayer()")
    return replace_once(source, "    TestPlayer();", "    TestPlayer();\n    TestGunfire();")


def check(module: Path, spatial: bool) -> tuple[list[str], list[str], list[str]]:
    trace = state_check.run(module, "1_4", 0, spatial=spatial, duration=18)
    suffix = "-spatial" if spatial else ""
    log = (state_check.OUT / f"1_4-0-1{suffix}.log").read_text(errors="replace")
    rounds = re.findall(r"^\[round\] (.*)$", log, re.M)
    voices = re.findall(r"^\[rifle\] (\d+) (\d+) (\d+) (\d+)$", log, re.M)
    heights: dict[str, set[int]] = {}
    for handle, value in re.findall(r"^\[height\] (\d+) (-?\d+)$", log, re.M):
        heights.setdefault(handle, set()).add(int(value))
    expected = [0, 700, -700, 4500, -4500, 3000, -3000, 1500, 0, 0] if spatial else [0] * 10
    if list(heights.values()) != [{value} for value in expected]:
        raise ValueError(f"Wrong rifle elevations, spatial={spatial}, {heights}")
    if len(trace) < 600 or len(rounds) != 10 or len(voices) != 10:
        raise ValueError(f"Incomplete replay ({len(trace)} ticks, {len(rounds)} shots, {len(voices)} voices)")
    for index, row in enumerate(voices):
        tick, angle, placed, volume = map(int, row)
        positioned = spatial and index < 8
        target = index * 8192 if positioned else 0
        error = (angle - target + 32768) % 65536 - 32768
        if tick != 180 + index * 40 or placed != positioned or abs(error) > 2 or not volume:
            raise ValueError(f"Unexpected voice at index {index}, spatial={spatial}, {row}")
    return trace[:600], rounds, [row[3] for row in voices]


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        state_check.OUT = Path(directory)
        module = build(state_check.OUT, ("input", "Moh2", "weapon", "ea/snd/snddrv.c"), instrument)
        if check(module, False) != check(module, True):
            raise ValueError("Player state, shot velocity, event data or volume changed")
    print("8 bearings and elevations, player and Mono verified. Matching weapon traces and 600 updates.")


if __name__ == "__main__":
    main()
