"""Compare render-facing mouse response and authoritative state on a private disc."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import body_benchmark as body
from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "mouse-check"

# Keep the movement, crouch and live shot outside the mouse test interval.
# TestMouse injects before and after input sampling and after the camera
# is latched, with a quiet interval to check the first response and handoff.
INJECT = r"""
        extern int testTick;
        if (dev == 0 && testTick > 0) {
            const int t = testTick;
            s_native[0].held = s_native[0].pressed = 0;
            if (t >= 750 && t < 875) s_native[0].held |= NATIVE_ACTION_FORWARD;
            if ((t >= 940 && t < 980) || (t >= 1030 && t < 1040))
                s_native[0].held |= NATIVE_ACTION_CROUCH;
            if (t >= 1580 && t < 1600) s_native[0].held |= NATIVE_ACTION_FIRE;
            TestMouse(1);
        }
"""

PULSES = r"""
extern int testTick;
namespace frontline {void AddMouseLook(int,float,float);}
void TestMouse(int phase) {
    int index = testTick - 1100;
    if (index < 0 || index >= 360 || index % 6 || index / 6 % 3 != phase) return;
    float dx = index % 12 ? -.02f : .02f;
    float dy = index % 24 < 12 ? -.01f : .01f;
    auto ns = TestNow();
    frontline::AddMouseLook(0, dx, dy);
    fprintf(stderr,"[mouse] %d %lld %d %f %f\n", testTick, ns, phase, dx, dy);
}
"""

CLOCK = r"""
#include <stdio.h>
#include <chrono>
static long long TestNow() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
"""

# Read the game view and the transform actually provided to the world
# vertex path separately. A preview must not change the former.
RENDER = r"""
extern int testTick;
extern float testEye[3][4];
void TestMouse(int);
bool EnhancedProjection(float rows[3][4], const float* projection);
static void TestDraw() {
    static int last;
    if (testTick < 1098 || testTick > 1505 || testTick == last) return;
    last = testTick;
    float rotation[3][4] = {};
    float proj[8] = {0,1,0,1};
    bool turned = EnhancedProjection(rotation, proj);
    auto ns = TestNow();
    float forward[3] = {};
    for (int i=0;i<3;i++) {
        if (turned) {
            for (int j=0;j<3;j++) forward[i] -= rotation[2][j]*testEye[j][i];
        } else forward[i] = -testEye[2][i];
    }
    fprintf(stderr,"[world] %d %lld %d %.8f %.8f %.8f\n",
        testTick,ns,turned,forward[0],forward[1],forward[2]);
    TestMouse(2);
}
"""


def instrument(name, source):
    if name == "Moh2":
        source = body.instrument(name, source, True)
        source = replace_once(source, "if (!g_Shell.field_0x18EC) {", "if (false) {")
        return replace_once(
            source,
            "    int clip = 0, reserve = 0;",
            r"""    fprintf(stderr,"[aim] %d %a %a %d %a\n",testTick,p->m_yaw,p->m_pitch,p->m_crouched,p->m_eyeHeight);
    int clip = 0, reserve = 0;""",
        )
    if name == "input":
        anchor = "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);"
        axis = "        ApplyNativeInput(this, dev, events);"
        source = replace_once(
            source,
            axis,
            axis
            + r"""
        // Replay mapped horizontal and vertical stick values in both builds.
        extern int testTick;
        if (dev == 0 && testTick >= 890 && testTick < 910) {
            events[9].value = testTick < 900 ? 32 : -32;
            events[10].value = testTick < 900 ? -16 : 16;
        }""",
        )
        return (
            CLOCK
            + PULSES
            + replace_once(
                source,
                anchor,
                "        if (dev == 0) TestMouse(0);\n" + anchor + INJECT,
            )
        )
    if name == "scene":
        anchor = "        FEBodyView(&view[0][0]);"
        return "float testEye[3][4];\n" + replace_once(
            source,
            anchor,
            anchor + "\n        __builtin_memcpy(testEye,view,sizeof(view));",
        )
    return (
        CLOCK
        + RENDER
        + replace_once(
            source,
            "    NativeDrawClass(NATIVE_DRAW_WORLD);",
            "    NativeDrawClass(NATIVE_DRAW_WORLD);\n    TestDraw();",
        )
    )


def run(module, mode, runner=RUNNER):
    log = OUT / (mode + ".log")
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))
    }
    if not mode.startswith("classic"):
        env["FE_MISSION"] = "1"
    if mode in ("on", "hold"):
        env["FE_PREVIEW"] = "1"
    if mode == "hold":
        env["FE_HOLD"] = "1"
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(
            FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_CARD_A=card,
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern",
            FRONTLINE_HFR_RATE="60",
            FRONTLINE_RESOLUTION="480",
            FRONTLINE_MSAA="1",
            FRONTLINE_WIDESCREEN="16:10",
            FE_SMOKE="1",
            FE_SECOND_STAGE="1",
            FE_BENCHMARK="1",
            FE_COVER="1",
            FE_BODIES="1",
        )
        if mode.startswith("classic"):
            env.update(
                FRONTLINE_RENDERER="gx",
                FRONTLINE_WIDESCREEN="4:3",
                FE_COVER="0",
                FE_BODIES="0",
            )
        buttons = ",".join(f"{n}:A" for n in range(3, 23, 3))
        subprocess.run(
            [runner, DISC, "56", "-", buttons],
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=85,
        )
    return log.read_text(errors="replace")


def original(name, source):
    # Older runtimes expose only the base eye. Use its direction unmodified.
    result = instrument(name, source)
    if name == "renderlist":
        result = replace_once(
            result,
            "bool turned = EnhancedProjection(rotation, proj);",
            "bool turned = false;",
        )
    return result


def entries(log, label):
    prefix = "[" + label + "] "
    return [
        line[len(prefix) :].split()
        for line in log.splitlines()
        if line.startswith(prefix)
    ]


def gameplay(log):
    states = entries(log, "state")[:1800]
    aims = entries(log, "aim")[:1800]
    ticks = [str(n) for n in range(1, 1801)]
    if [row[1] for row in states] != ticks or [row[0] for row in aims] != ticks:
        raise ValueError("Incomplete 1800-tick replay")
    if states[749][2:5] == states[874][2:5] or states[1578][7] == states[-1][7]:
        raise ValueError("Expected both movement and a live shot")
    if any(aims[888][axis] == aims[898][axis] for axis in (1, 2)):
        raise ValueError("Expected stick movement on both axes")
    return states, aims


def latency(log, preview):
    from math import dist
    from statistics import median

    from benchmark import percentile

    frames = {
        int(t): (int(ns), int(turn), tuple(map(float, f)))
        for t, ns, turn, *f in entries(log, "world")
    }
    groups = [[], [], []]
    for t, ns, phase, dx, dy in entries(log, "mouse"):
        t, ns, phase = int(t), int(ns), int(phase)
        start = frames[t - 1][2]
        settled = frames[t + 3][2]
        if (settled[0] - start[0]) * float(dx) < 0.0003 or (
            settled[2] - start[2]
        ) * float(dy) < 0.00008:
            raise ValueError(f"Wrong direction or missing turn at tick {t}")
        response = next(i for i in range(4) if dist(start, frames[t + i][2]) > 0.002)
        expected = (0, 0, 1) if preview else (1, 2, 2)
        if response != expected[phase]:
            raise ValueError(
                f"Expected {expected[phase]} ticks for phase {phase}, got {response} at {t}"
            )
        for i in range(4):
            _, moved, view = frames[t + i]
            target = start if i < response else settled
            if dist(view, target) > 0.00001 or moved != int(
                preview and response <= i < (1, 2, 2)[phase]
            ):
                raise ValueError(f"Double turn or bad handoff at {t + i}")
        elapsed = (frames[t + response][0] - ns) / 1e6
        if elapsed < 0:
            raise ValueError("Response predates injection")
        groups[phase].append(elapsed)
    if any(len(times) != 20 for times in groups):
        raise ValueError("Missing input pulses")
    for label, times in zip(
        ("before sample", "after sample", "after latch", "pooled"),
        [*groups, [value for group in groups for value in group]],
    ):
        print(
            f"  {label:16s} n={len(times)} median={median(times):.3f} ms p95={percentile(times, 95):.3f} ms"
        )
    return [median(group) for group in groups]


def validate(logs):
    baseline = gameplay(logs["off"])
    for mode in ("previous", "on"):
        if mode in logs and gameplay(logs[mode]) != baseline:
            raise ValueError(f"{mode} differs from preview off")
    for mode, expected in (("on", "1100"), ("hold", "1010")):
        _, aims = gameplay(logs[mode])
        crouch = "".join(aims[t - 1][3] for t in (960, 1000, 1035, 1070))
        if crouch != expected:
            raise ValueError(f"Wrong crouch sequence {mode}: {crouch}")
    print("1800 matching updates, crouch press/release checks passed")
    results = {}
    for mode, log in logs.items():
        print(mode)
        results[mode] = latency(log, mode in ("on", "hold"))
    for control in ("previous", "off"):
        if control in results and any(
            a >= b for a, b in zip(results["on"], results[control])
        ):
            raise ValueError(
                "Preview should reduce median latency at every injection phase"
            )


def compare_classic(before, after):
    if any(
        "classic=1 scale=1 aa=1 frame=640x448" not in log for log in (before, after)
    ):
        raise ValueError("Missing original framing in Classic")
    world = entries(after, "world")
    if (
        gameplay(before) != gameplay(after)
        or len(world) != 408
        or any(row[2] != "0" for row in world)
    ):
        raise ValueError("Classic input or projection changed")
    print("Classic GX matched for 1800 updates without any preview turns")


def main():
    args = argparse.ArgumentParser()
    args.add_argument(
        "--before", type=Path, help="CMake build of the previous revision"
    )
    before = args.parse_args().before
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    names = ("input", "Moh2", "scene", "renderlist")
    logs = {}
    if before:
        baseline = OUT / "previous"
        baseline.mkdir(exist_ok=True)
        old = build(baseline, names, original, before.resolve())
        print("previous", flush=True)
        logs["previous"] = run(
            old, "previous", before.resolve() / "apps/headless/frontline_headless"
        )
    module = build(OUT, names, instrument)
    for mode in ("off", "on", "hold"):
        print(mode, flush=True)
        logs[mode] = run(module, mode)
    validate(logs)
    if before:
        compare_classic(
            run(
                old,
                "classic-before",
                before.resolve() / "apps/headless/frontline_headless",
            ),
            run(module, "classic-after"),
        )


if __name__ == "__main__":
    main()
