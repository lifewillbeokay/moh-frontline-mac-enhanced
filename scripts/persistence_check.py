"""Exercise persistent campaign slots across separate processes on temporary cards."""

import argparse
import re
import tempfile
from pathlib import Path

import body_benchmark
import state_check
import state_clock
from benchmark import measure
from game_probe import DISC, ROOT, RUNNER, build, run_probe
from sources import replace_once
from verify import verify

OUT = ROOT / "persistent-check"

# Never place a test slot or synthetic inputs in the normal game.
TRACE = r"""
    extern u32 seed[6];
    fprintf(stderr,"[world] %d %x %x %x %x %x %x",testTick,
            seed[0],seed[1],seed[2],seed[3],seed[4],seed[5]);
    for (auto* a = g_scene.m_pFirstAnim; a; a = a->m_pNextAnim) {
        auto* s = a->AsSoldierObject();
        if (!s || !s->m_pScriptObject) continue;
        auto* actor = s->m_pScriptObject;
        auto* pos = s->m_tm.m[3];
        fprintf(stderr," %d,%a,%a,%a",actor->m_uniqueID,pos[0],pos[1],pos[2]);
        if (actor->m_class && actor->m_threads)
            for (int i = 0; i < actor->m_class->m_numThreads; ++i) {
                auto& t = actor->m_threads[i];
                fprintf(stderr,",%u,%u,%u",t.m_state,t.m_flags,NativePtrToAddr(t.m_pc));
            }
    }
    if (!strcmp(getenv("PROBE_MAP"), "1_2")) {
        for (auto* d = g_scene.m_pFirstStatic; d; d = d->m_pNextStatic) {
            auto* script = d->m_pScriptObject;
            if (!script || script->m_uniqueID != 250) continue;
            if (testTick == 300)
                BSSendMessage(31,script,script->m_trigger,g_scene.GetPlayer(0)->m_pScriptObject,nullptr);
            fprintf(stderr," door=%a,%a,%a,%a,%d",d->m_tm.m[3][0],d->m_tm.m[3][1],
                    d->m_tm.m[0][0],d->m_tm.m[0][1],d->m_collisionId);
        }
    }
    fprintf(stderr,"\n");
"""
COMMANDS = r"""
            const char* ops = getenv("PROBE_SAVES");
            while (ops && *ops) {
                int tick, slot;
                if (sscanf(ops, "%d/%d", &tick, &slot) == 2 && tick == testTick) {
                    if (slot) SelectState(slot, false);
                    else EnhancedQuick(false);
                }
                ops = strchr(ops, ',');
                if (ops) ++ops;
            }
            states::point();
"""


def instrument(name: str, source: str, *, timing: bool = False) -> str:
    source = state_check.instrument(name, source)
    if name == "input":
        return source
    source = r"""
#include <cstring>
#include "native/address.h"
#include "game/bsmessage.h"
#include "game/static_obj.h"
extern "C" bool FEStateConfigure(const char*,int);
extern "C" int FEStateAsk(int);
""" + source
    source = replace_once(source, "    FEStateReady();", """
    if (!FEStateConfigure(getenv("PROBE_STATES"), atoi(getenv("PROBE_MODE")))) abort();
    FEStateReady();""")
    source = replace_once(source, "    if (testRoute) {", r"""
    if (const char* slot = getenv("PROBE_COLD")) {
        testRoute = false;
        fprintf(stderr,"[ask] %d\n", FEStateAsk(atoi(slot)));
    } else if (testRoute) {""")
    source = replace_once(source, state_check.ROUTE, COMMANDS)
    if timing:
        source = replace_once(source, "    ++testTick;\n    dt = 1.0f;", "    ++testTick;")
        return replace_once(source, "    TestPlayer();", "")
    source = 'extern "C" void TestAudioStep(int);\n' + source
    source = replace_once(source, "    ++testTick;", "    ++testTick;\n    TestAudioStep(testTick);")
    return replace_once(source, "    TestPlayer();", "    TestPlayer();" + TRACE)


def run(module: Path, store: Path, stage: str, label: str, *, saves: str = "", slot: int | None = None,
        mode: int = 1, stop: int = 510, timing: bool = False) -> str:
    def finished(log: str) -> bool:
        return f"[state] tick {stop} " in log or "[ask] -" in log

    seconds = 46 if timing else max(32, stop // 50 + 15)
    return run_probe(module, OUT / f"{stage}-{label}.log", seconds, timeout=seconds + 42,
                     until=None if timing else finished, runner=RUNNER if timing else OUT / "clock",
                     options=dict(FE_MISSION=1, FE_BODIES=1, FE_SPATIAL=1, FRONTLINE_AUDIO_LOG=1,
                                  FE_STATE_CHECK=1, PROBE_STATES=str(store), PROBE_MAP=stage, PROBE_LOADS=0,
                                  PROBE_MODE=mode, PROBE_COLD=slot, PROBE_SAVES=saves,
                                  FRONTLINE_PERF=1 if timing else None, FE_BENCHMARK=1 if timing else None,
                                  FRONTLINE_RESOLUTION=1440 if timing else 480, FRONTLINE_WIDESCREEN="16:10",
                                  FRONTLINE_HFR_RATE=60, FRONTLINE_OFFSCREEN_SIZE="2560x1600"))


def trace(log: str, tick: int, count: int) -> list[str]:
    data = [line for line, t in re.findall(r"^(\[(?:state\] tick|world\]) (\d+) .*)$", log, re.M)
            if tick < int(t) <= tick + count]
    if len(data) != count * 2:
        raise ValueError(f"Expected {count} player and world updates after {tick}, got {len(data)} records")
    return data


def second_launch(module: Path, store: Path, stage: str, before: str, after: str, t: int) -> None:
    if "[state-file] completed slot=0 result=1" not in after:
        raise ValueError("Could not save after cold launch")
    again = run(module, store, stage, "second-load", slot=0, stop=t+190)
    first = re.search(r"\[state\] tick (\d+)", again)
    if not first or int(first[1]) != t+91 or "[states] verify differences=0" not in again:
        raise ValueError("Quick save did not advance")
    if trace(before, t+90, 90) != trace(again, t+90, 90):
        raise ValueError("Gameplay changed after a second restart")
    print("Quick overwritten after load and matched another 90 updates", flush=True)


def compare(module: Path, store: Path, stage: str, ticks: list[int]) -> None:
    actions = ",".join(f"{t}/{i}" for i, t in enumerate(ticks))
    before = run(module, store, stage, "save", saves=actions, stop=ticks[-1]+200)
    if before.count("completed slot=") != len(ticks) or "result=-" in before:
        raise ValueError(f"Failed save in {stage}")
    for i, t in enumerate(ticks):
        rewrite = stage == "6_2" and i == 0
        after = run(module, store, stage, f"load-{i}", slot=i, stop=t+190,
                    saves=f"{t+90}/0" if rewrite else "")
        if f"[states] load {i} result=1" not in after or "[states] verify differences=0" not in after:
            raise ValueError(f"Failed restoration in {stage} slot {i}")
        if trace(before, t, 180) != trace(after, t, 180):
            raise ValueError(f"Gameplay changed in {stage} slot {i}")
        if stage == "1_2" and len(set(re.findall(r"door=(\S+)", after))) < 2:
            raise ValueError("No moving door after the restore")
        if stage == "1_1" and not re.search(r"\[pose\] rebuilt poses=[1-9]", after):
            raise ValueError("No restored enemy pose")
        if rewrite:
            second_launch(module, store, stage, before, after, t)
        print(stage, i, "restored and matched 180 updates", flush=True)


def body_probe(name: str, source: str) -> str:
    if name == "Moh2":
        return instrument(name, source)
    return body_benchmark.instrument(name, source, fixed=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timing", action="store_true")
    p.add_argument("--bodies", action="store_true")
    args = p.parse_args()
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        store = Path(tmp)
        if not args.timing:
            state_clock.runner(OUT)
        if args.bodies:
            units = ("input", "Moh2", "Soldier_object", "objcreate")
            compare(build(OUT, units, body_probe), store, "1_1", [2550])
            return
        module = build(OUT, ("input", "Moh2"), lambda n, s: instrument(n, s, timing=args.timing))
        if args.timing:
            for name, saves, slot in (("base", "", None), ("write", "750/0,1400/1,1900/2", None), ("resume", "", 0)):
                log = run(module, store, "6_2", name, timing=True, saves=saves, slot=slot)
                if "scale=3 aa=1 frame=2160x1344" not in log or " playing=1" not in log:
                    raise ValueError("Benchmark missed 3× gameplay")
                if (name == "write" and log.count("completed slot=") != 3) or "result=-" in log:
                    raise ValueError(f"Failed transfer during {name}")
                if slot is not None and f"[states] load {slot} result=1" not in log:
                    raise ValueError("No successful relaunch")
                print(name, measure(log, 10, 45, 60), flush=True)
        else:
            compare(module, store, "6_2", [180, 280, 400, 520, 640, 760])
            compare(module, store, "2_3", [206])
            compare(module, store, "1_2", [312])


if __name__ == "__main__":
    main()
