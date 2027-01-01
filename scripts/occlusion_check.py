"""Probe real scene geometry, compare hearing and gameplay, and time normal play."""

import argparse
import re
from pathlib import Path

import state_check
from benchmark import measure
from game_probe import DISC, ROOT, build, run_probe
from sources import replace_once
from verify import verify

OUT = ROOT / "occlusion-check"

GEOMETRY = r"""
#include <cstring>
#include <cstdio>
#include <cstdlib>

// Move only the collision volume of the manor door in this disposable
// module. Restore it before the game can advance or process contacts.
static bool TestDoor() {
    for (auto* door=g_scene.m_pFirstStatic; door; door=door->m_pNextStatic) {
        auto* script = door->GetScriptObject();
        if (!script || !script->m_class || strcmp(script->m_class->m_name, "DoorSwingCW")) continue;
        auto* panel = door->m_pWorldVolume;
        if (!panel || !door->m_pLocalVolume) continue;
        CVector3 lo, hi;
        panel->GetExtents(lo, hi);
        float ear[] = {lo.x-.4f, (lo.y+hi.y)/2, (lo.z+hi.z)/2};
        CVector3 other(hi.x+.4f, ear[1], ear[2]);
        auto blocked = [&] { return acoustics::blocked(ear, other, g_scene); };
        bool closed = blocked();
        auto moved = door->m_tm;
        moved.m[3][1] += 2;
        panel->TransformedCopy(*door->m_pLocalVolume, moved);
        bool open = !blocked();
        panel->TransformedCopy(*door->m_pLocalVolume, door->m_tm);
        bool shut = blocked();
        auto id = door->m_collisionId;
        door->m_collisionId = -1;
        bool disabled = !blocked();
        door->m_collisionId = id;
        return closed && open && shut && disabled;
    }
    return false;
}

void TestPaths() {
    const float* eye = g_scene.GetPlayer(0)->m_camera.m_localToWorld.m[3];
    const float x = eye[0], y = eye[1], z = eye[2];
    const CVector3 near(x+1, y, z);
    bool clear = !acoustics::blocked(eye, near, g_scene);
    bool floor = acoustics::blocked(eye, CVector3(x,y,z-4), g_scene);
    const float lower[] = {x,y,z-4};
    bool ceiling = acoustics::blocked(lower, CVector3(x,y,z), g_scene);
    bool wall = false;
    for (int i = 0; i < 16; ++i) {
        float angle = i * .39269908f;
        if (acoustics::blocked(eye, CVector3(x+20*cosf(angle),y+20*sinf(angle),z), g_scene)) wall = true;
    }
    fprintf(stderr,"[paths] clear=%d floor=%d ceiling=%d wall=%d door=%d\n",
            clear,floor,ceiling,wall,TestDoor());
}
"""

STATE = r"""
    extern u32 seed[6];
    fprintf(stderr,"[rng] %d %x %x %x %x %x %x\n",testTick,
            seed[0],seed[1],seed[2],seed[3],seed[4],seed[5]);
    for (auto* node=g_scene.m_pFirstAnim; node; node=node->m_pNextAnim) {
        auto* s = node->AsSoldierObject();
        if (!s || !s->m_pScriptObject) continue;
        const auto* pos = s->m_tm.m[3];
        fprintf(stderr,"[soldier] %d %d %a %a %a\n",testTick,
                s->m_pScriptObject->m_uniqueID,pos[0],pos[1],pos[2]);
    }
    // The disguise can suppress footsteps. Exercise both noise types
    // through the original hearing rules, including their cooldowns.
    if (testTick == 320) MakeNoise(g_scene.GetPlayer(0), 0x33, 3.f, 1);
    if (testTick == 420) MakeNoise(g_scene.GetPlayer(0), 0x34, 6.f, 10);
    extern void TestPaths();
    if (testTick == 150 && getenv("FE_GEOMETRY")) TestPaths();
"""

NOISE = r"""
    extern int testTick;
    fprintf(stderr,"[noise] %d %d %a %a %a %a\n",testTick,info.m_type,info.m_volume,
            info.m_position.field_0x0,info.m_position.field_0x4,info.m_position.field_0x8);
"""
HEARD = r"""
            fprintf(stderr,"[heard] %d %d %d %a %d\n",testTick,info.m_type,
                    obj->GetScript() ? obj->GetScript()->m_uniqueID : -1,data->m_loudness,delay);
"""


def instrument(name: str, source: str, *, timing: bool = False) -> str:
    if name == "sound":
        header = (ROOT.parent / "apple/SoundPath.hpp").read_text()
        header = replace_once(header, "#pragma once", "#include <cstdlib>")
        header = replace_once(header, "    if (!scene.m_world)",
                              '    static const bool bypass = getenv("FE_BYPASS") != nullptr;\n'
                              '    if (bypass || !scene.m_world)')
        source = replace_once(source, '#include "SoundPath.hpp"', header + GEOMETRY)
        anchor = "    return {source.x, source.y, source.z,"
        if timing:
            return source
        return replace_once(source, anchor, '    if (blocked) fprintf(stderr, "[blocked]\\n");\n' + anchor)
    if name == "AIObject":
        anchor = "void CAIObject::PropagateSoundToAllObjects(const CAIFilterSoundInfo& info, CAIObject* list) {"
        source = replace_once(source, anchor, anchor + NOISE)
        anchor = "\n            BSRegisterTimerEvent(delay, info.m_type, obj->GetScript(), data, TIMER_KEEP_EARLIER);"
        return '#include <cstdio>\n' + replace_once(source, anchor, HEARD + anchor)
    source = state_check.instrument(name, source)
    if name != "Moh2":
        return source
    if timing:
        source = replace_once(source, "    ++testTick;\n    dt = 1.0f;", "    ++testTick;")
        return replace_once(source, "    TestPlayer();", "")
    source = replace_once(source, "static void TestPlayer()", '#include "game/bsbifunc.h"\nstatic void TestPlayer()')
    return replace_once(source, "    TestPlayer();", "    TestPlayer();" + STATE)


def replay(module: Path, stage: str, bypass: bool) -> list[str]:
    log = run_probe(module, OUT / f"{stage}-{int(bypass)}.log", 21, timeout=60,
                    until=lambda s: "[state] tick 605 " in s,
                    options=dict(FE_MISSION=1, FE_SPATIAL=1, FE_BODIES=1, FE_STATE_CHECK=1,
                                 PROBE_MAP=stage, PROBE_LOADS=0, FRONTLINE_AUDIO_LOG=1,
                                 FE_BYPASS=1 if bypass else None,
                                 FE_GEOMETRY=1 if stage == "2_3" and not bypass else None))
    if stage == "2_3" and not bypass and "[paths] clear=1 floor=1 ceiling=1 wall=1 door=1" not in log:
        raise ValueError(re.findall(r"^\[paths\].*", log, re.M))
    trace = state_check.validate(log, stage, 0)
    if len(trace) < 600 or "Render failed" in log or ("[blocked]" in log) == bypass:
        raise ValueError(f"Incomplete replay or inactive occlusion comparison in {stage}")
    return [s for s, tick in re.findall(r"^(\[(?:state|soldier|noise|heard|rng)\] (?:tick )?(\d+) .*)$", log, re.M)
            if 1 <= int(tick) <= 600]


def compare(module: Path, stage: str) -> None:
    control = replay(module, stage, True)
    test = replay(module, stage, False)
    if test != control:
        raise ValueError(f"Gameplay or hearing changed in {stage}")
    heard = [s for s in test if s.startswith("[heard]")]
    if not heard or not any(s.startswith("[soldier]") for s in test):
        raise ValueError(f"No soldier or AI hearing data in {stage}")
    feet = sum(s.split()[2] == "51" for s in heard)
    if (stage == "6_2") != bool(feet):
        raise ValueError("Unexpected footstep hearing for disguise or bunker")
    print(stage, "600 matching updates,", len(heard), "matching AI hearing events,", feet, "footsteps", flush=True)


def performance() -> None:
    module = build(OUT, ("input", "Moh2", "sound"), lambda n, s: instrument(n, s, timing=True), stem="timing")
    for bypass in (True, False):
        log = run_probe(module, OUT / f"timing-{int(bypass)}.log", 41, timeout=80,
                        options=dict(FRONTLINE_PERF=1, FE_BENCHMARK=1, FE_MISSION=1,
                                     FE_BODIES=1, FE_SPATIAL=1, FRONTLINE_AUDIO_LOG=1,
                                     FRONTLINE_RESOLUTION=1440, FRONTLINE_WIDESCREEN="16:10",
                                     FRONTLINE_HFR_RATE=60, FRONTLINE_OFFSCREEN_SIZE="2560x1600",
                                     PROBE_MAP="2_3", PROBE_LOADS=0, FE_BYPASS=1 if bypass else None))
        if ("[test] level 0 2 3 difficulty" not in log or "scale=3 aa=1 frame=2160x1344" not in log
                or "Render failed" in log or not re.search(r"\[spatial\] [1-9]\d* directional voices", log)):
            raise ValueError("Unexpected stage, renderer or audio failure")
        print("bypass" if bypass else "occlusion", measure(log, 10, 40, 60), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    if args.timing:
        performance()
        return
    module = build(OUT, ("input", "Moh2", "sound", "AIObject"), instrument)
    for stage in ("2_3", "6_2"):
        compare(module, stage)


if __name__ == "__main__":
    main()
