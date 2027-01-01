"""Replay the complete cell-to-balcony walk with the stage's own loading triggers."""
import itertools
import math
import re
from pathlib import Path

import state_check
from benchmark import measure
from game_probe import DISC, ROOT, build, run_probe
from sources import replace_once
from verify import verify

OUT = ROOT / "gerrit-check"

# Only reposition the player. Start the placed prisoner with the game's
# factory and release message, leaving his path and script intact.
STAGE = r"""
#include "game/propdat.h"
#include "game/bsmessage.h"
#include "game/objcreate.h"
#include <cstdio>
#include <cstdlib>

extern int testTick;
static void Escort(CScene& scene) {
    static int turn;
    static const bool backtrack = getenv("FE_BACKTRACK") != nullptr;
    auto* player = scene.GetPlayer(0);
    const CVector3 hall(236.1f,46.22f,17.95f);
    if (testTick == 145) scene.m_world->Acquire({{14,13,12,11}}, true);
    if (testTick == 185) {
        player->SetPosition(hall);
        CreateObject(&g_pTriggerObjects[34], 0, nullptr);
    }
    if (testTick <= 185) return;
    for (auto* a = scene.m_pFirstAnim; a; a = a->m_pNextAnim) {
        auto* s = a->AsSoldierObject();
        auto* bs = s ? s->m_pScriptObject : nullptr;
        if (!bs || !bs->m_class) continue;
        const auto* pos = s->m_tm.m[3];
        if (strcmp(bs->m_class->m_name, "Prisoner_Buddy")) {
            fprintf(stderr,"[other] %d %d %d %a %a %a\n",testTick,bs->m_uniqueID,
                    bs->m_threads[0].m_state,pos[0],pos[1],pos[2]);
            continue;
        }
        if (testTick == 210) BSSendMessage(0x48,bs,bs->m_trigger,bs,nullptr);
        auto& walk = s->m_aiDoodad.m_pFilter->m_pAIObject->m_splinePath;
        if (backtrack && !turn && walk.m_segmentIndex >= 28 && pos[1] < 1.f) {
            turn = testTick;
            player->SetPosition(CVector3(233.9f,51.95f,17.95f));
        }
        if (turn && testTick == turn + 300) player->SetPosition(hall);
        fprintf(stderr,"[escort] %d %d %d %d %a %a %a\n",testTick,bs->m_threads[0].m_state,
                walk.m_segmentIndex,scene.m_world->GetCompartment(14) != nullptr,pos[0],pos[1],pos[2]);
    }
}
"""


def instrument(name: str, source: str) -> str:
    if name == "scene":
        anchor = "void CScene::Update(float dt) {"
        return replace_once(source, anchor, STAGE + anchor + "\n    Escort(*this);")
    if name == "Soldier_object":
        return replace_once(source, "if (waitForBalcony(*this)) Halt();",
                            'if (waitForBalcony(*this) && !getenv("FE_CONTROL")) Halt();')
    source = state_check.instrument(name, source)
    if name == "input":
        return replace_once(source, "if (testTick > 185 && testTick < 275) s_native[dev].held = NATIVE_ACTION_FORWARD;", "")
    return replace_once(source, "    ++testTick;\n    dt = 1.0f;",
                        '    ++testTick;\n    if (!getenv("FE_LIVE")) dt = 1.0f;')


def run(module: Path, *, backtrack: bool, control: bool, live: bool = False) -> str:
    path = OUT / f"{int(backtrack)}-{int(control)}-{int(live)}.log"
    trace = run_probe(module, path, 112, timeout=150,
                      options=dict(PROBE_MAP="2_3", PROBE_LOADS=0, FE_MISSION=1, FE_BODIES=1, FE_STATE_CHECK=1,
                                   FE_BACKTRACK=1 if backtrack else None, FE_CONTROL=1 if control else None,
                                   FE_LIVE=1 if live else None, FE_BENCHMARK=1, FRONTLINE_HFR_RATE=60,
                                   FRONTLINE_PERF=1, FRONTLINE_OFFSCREEN_SIZE="2560x1600",
                                   FRONTLINE_WIDESCREEN="16:10", FRONTLINE_RESOLUTION=1440 if live else 480))
    state_check.validate(trace, "2_3", 0)
    if "Render failed" in trace or "[escort] 6100 " not in trace:
        raise ValueError(f"Incomplete escort in {path}")
    return trace


def validate(trace: str, *, backtrack: bool, broken: bool = False) -> None:
    rows = [line.split() for line in trace.splitlines() if line.startswith("[escort] ")]
    if [int(row[1]) for row in rows] != list(range(186, 186 + len(rows))):
        raise ValueError("Missing or duplicate escort samples")
    approach = [row for row in rows if int(row[3]) >= 28]
    unloaded = [row for row in approach if row[4] == "0"]
    if not approach or approach[-1][4] != "1" or bool(unloaded) != backtrack:
        raise ValueError("Wrong balcony streaming sequence")
    if backtrack and len(unloaded) < 290:
        raise ValueError("Backtrack was too brief")
    if broken:
        if float.fromhex(approach[-1][-1]) > -90 or approach[-1][2] != "3":
            raise ValueError("Control did not reproduce the fall")
        return
    if unloaded and len({tuple(row[5:]) for row in unloaded}) != 1:
        raise ValueError("Moved without the balcony")
    positions = [tuple(map(float.fromhex, row[5:])) for row in approach]
    if min(p[2] for p in positions) < 22 or approach[-1][2] != "8":
        raise ValueError("Did not reach the balcony interaction on foot")
    if any(math.dist(a, b) > .15 for a, b in itertools.pairwise(positions)):
        raise ValueError("Discontinuity in the balcony approach")
    arrival = next(row[1] for row in approach if row[2] == "8")
    print("Arrival", arrival, "absent updates", len(unloaded), flush=True)


def samples(trace: str, backtrack: bool) -> list[str]:
    pattern = r"^(\[(state|other|escort)\] (?:tick )?(\d+) .*)$"
    rows = re.findall(pattern, trace, re.M)
    if [int(t) for _, kind, t in rows if kind == "state" and int(t) <= 6100] != list(range(1, 6101)):
        raise ValueError("Incomplete player trace")
    return [line for line, kind, tick in rows if int(tick) <= 6100 and (not backtrack or kind != "escort")]


def compare(control: str, fixed: str, backtrack: bool) -> None:
    validate(control, backtrack=backtrack, broken=backtrack)
    validate(fixed, backtrack=backtrack)
    before = samples(control, backtrack)
    if not any(s.startswith("[other]") for s in before) or before != samples(fixed, backtrack):
        raise ValueError("Unexpected gameplay difference")
    print(len(before), "identical samples", flush=True)


def timing(trace: str) -> None:
    validate(trace, backtrack=True)
    if "scale=3 aa=1 frame=2160x1344" not in trace:
        raise ValueError("Expected 3x Metal widescreen")
    window = measure(trace, 80, 105, 60)
    print(window)
    if window["distinct_fps"] < 59.4 or window["over_50ms"]:
        raise ValueError("Below the 60 Hz target during the escort")


if __name__ == "__main__":
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("scene", "Soldier_object", "Moh2", "input"), instrument)
    for back in (False, True):
        compare(run(module, backtrack=back, control=True), run(module, backtrack=back, control=False), back)
    timing(run(module, backtrack=True, control=False, live=True))
