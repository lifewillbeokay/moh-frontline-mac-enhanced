"""Replay the opening with a private card and compare game time with presentation."""

import argparse
import itertools
import json
import math
import re
import subprocess
from pathlib import Path
from statistics import mean
from typing import TypedDict

from game_probe import DISC, ROOT, build, run_probe
from smoke import SAMPLE, campaign_inputs, walked
from verify import verify

NTSC = 60000 / 1001
OUT = ROOT / "performance"
COST = re.compile(r"\[perf\] [\d.]+ fps .*? cpu ([\d.]+) \| gpu ([\d.]+)")
COMPARE = re.compile(r"\[nativeverify\] (\d+) frame copies compared, (\d+) differed")


def percentile(values: list[float], percent: float) -> float:
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


Event = tuple[float, int, float]


def sample_window(trace: str, start: float, stop: float) -> tuple[list[Event], list[Event], list[float], list[float]]:
    steps: list[Event] = []
    shows: list[Event] = []
    cpu, gpu = [], []
    current = 0.0
    for line in trace.splitlines():
        if line.startswith(("[step] ", "[show] ")):
            kind, micros, serial, value = line.split()
            current = int(micros) / 1e6
            if start <= current < stop:
                target = steps if kind == "[step]" else shows
                target.append((current, int(serial), float(value)))
        elif start + 1 <= current < stop and (cost := COST.match(line)):
            cpu.append(float(cost[1]))
            gpu.append(float(cost[2]))

    for events in (steps, shows):
        if (
            len(events) < 2
            or events[0][0] - start > 0.25
            or stop - events[-1][0] > 0.25
        ):
            raise ValueError("Incomplete sample window")
        if any(b[0] <= a[0] or b[1] < a[1] for a, b in itertools.pairwise(events)):
            raise ValueError("Clock or frame ID went backwards")
    if any(blank for _, _, blank in shows):
        raise ValueError("Blank frames inside gameplay window")
    if any(dt < 1 or not dt.is_integer() for _, _, dt in steps):
        raise ValueError("Unexpected fractional or zero scene delta")

    return steps, shows, cpu, gpu


class HardwareTimes(TypedDict, total=False):
    cpu_ms: float
    gpu_ms: float


class Window(HardwareTimes):
    seconds: list[float]
    updates_hz: float
    ticks: int
    retraces: int
    speed_percent: float
    combined_steps: int
    callbacks_hz: float
    distinct_fps: float
    repeats: int
    p95_ms: float
    p99_ms: float
    max_ms: float
    over_25ms: int
    over_50ms: int


def measure(trace: str, start: float, stop: float, hz: float) -> Window:
    """Wall-clock window in seconds. Count each simulation delta once."""
    steps, shows, cpu, gpu = sample_window(trace, start, stop)
    # The first step's dt belongs to the interval BEFORE the first timestamp.
    elapsed = steps[-1][0] - steps[0][0]
    ticks = int(sum(dt for _, _, dt in steps[1:]))
    retraces = steps[-1][1] - steps[0][1]
    speed = ticks / (elapsed * NTSC)
    # The input loop can straddle a retrace before reading GetVSyncs().
    if abs(ticks - retraces) > 1 or abs(speed - 1) > 0.005:
        raise ValueError(
            f"Game clock drift: {ticks} ticks, {retraces} retraces in {elapsed:.4f}s"
        )
    span = shows[-1][0] - shows[0][0]
    rate = (len(shows) - 1) / span
    if abs(rate / hz - 1) > 0.01:
        raise ValueError(
            f"Expected {hz} display callbacks per second, observed {rate:.2f}"
        )

    fresh = [shows[0][0]] + [b[0] for a, b in itertools.pairwise(shows) if a[1] != b[1]]
    if len(fresh) < 2:
        raise ValueError("No new frames")
    gaps = [1000 * (b - a) for a, b in itertools.pairwise(fresh)]
    result: Window = {
        "seconds": [start, stop],
        "updates_hz": round((len(steps) - 1) / elapsed, 3),
        "ticks": ticks,
        "retraces": retraces,
        "speed_percent": round(speed * 100, 3),
        "combined_steps": sum(dt > 1 for _, _, dt in steps[1:]),
        "callbacks_hz": round(rate, 3),
        "distinct_fps": round((len(fresh) - 1) / span, 3),
        "repeats": len(shows) - len(fresh),
        "p95_ms": round(percentile(gaps, 95), 3),
        "p99_ms": round(percentile(gaps, 99), 3),
        "max_ms": round(max(gaps), 3),
        "over_25ms": sum(ms > 25 for ms in gaps),
        "over_50ms": sum(ms > 50 for ms in gaps),
    }
    if cpu:
        result["cpu_ms"] = round(mean(cpu), 3)
        result["gpu_ms"] = round(mean(gpu), 3)
    return result


def copy_fixture(path: Path, card: Path) -> str:
    # Accept only a single two-block US profile. Never mount the source
    # directory, and never let the runner write back into the original.
    with path.open("rb") as stream:
        data = stream.read(64 + 2 * 8192 + 1)
    if (
        len(data) != 16448
        or data[:6] != b"GMFE69"
        or data[0x38:0x3A] != b"\x00\x02"
        or not re.fullmatch(rb"MOHFLx[0-9]{3}", data[8:40].rstrip(b"\0"))
    ):
        raise ValueError("Expected a US Frontline two-block GCI profile")
    with (card / "fixture.gci").open("xb") as stream:
        stream.write(data)
    return data[14:17].decode("ascii")


def analyze(trace: str, renderer: str, scene: str, hz: int, fixture: bool = False) -> dict[str, object]:
    metal = renderer == "metal"
    parity = scene == "parity"
    level = "6_2" if scene == "bunker" else "6_1"
    scale = 1 if parity else 3
    markers = [
        f"[bench] meshes={int(metal)} lighting=0 replay=0",
        f"[check] opened {level}",
        "[check] Metal samples=1",
    ]
    markers += ["[bench] profile load=1"] if fixture else []
    lines = set(trace.splitlines())
    for marker in markers:
        if marker not in lines:
            raise ValueError(f"Missing {marker}")
    samples = [tuple(map(int, row)) for row in SAMPLE.findall(trace)]
    if not samples or any(row[:3] != (1, scale, 1) for row in samples):
        raise ValueError("Wrong game mode, scale or AA")
    active = [
        row[5] for row in samples if row[3:5] == (720 * scale, 448 * scale) and row[-1]
    ]
    if len(active) < 2 or active[-1] <= active[0]:
        raise ValueError("Missing active 16:10 gameplay")
    if metal and not re.search(r"\[perf\] native: [1-9]\d* draws", trace):
        raise ValueError("No native geometry drawn")
    if parity:
        if not re.search(r"^\[particles\] Metal instances=[1-9]\d* compare=1$", trace, re.M):
            raise ValueError("GPU particles were not checked against GX")
        totals = COMPARE.findall(trace)
        if (
            not totals
            or int(totals[-1][0]) < 300
            or totals[-1][1] != "0"
            or "[nativeverify] copy " in trace
        ):
            raise ValueError("Missing or mismatched GX comparison")
        return {"matching_copies": int(totals[-1][0])}
    mission = trace.partition(f"[check] opened {level}\n")[2]
    shots = mission.partition("[check] fire\n")[2].count("[check] player shot")
    moved = walked(mission)
    if scene == "omaha" and (not moved or not shots):
        raise ValueError("No on-foot movement or successful player shot")
    windows = (
        [(45, 120), (120, 145), (145, 180), (45, 180)]
        if scene == "omaha"
        else [(55, 90)]
    )
    result: dict[str, object] = {
        "renderer": renderer,
        "scene": scene,
        "hz": hz,
        "shots": shots,
        "walked": moved,
        "windows": [measure(trace, a, b, hz) for a, b in windows],
    }
    result.update({"profile_loaded": True} if fixture else {})
    return result


def fill_states(name: str, source: str) -> str:
    # Only in the private instrumented .so. Keep the normal game clock and
    # the same campaign inputs. Fill all six slots before measurement.
    from sources import replace_once

    return replace_once(
        source,
        "            states::point();",
        """            static unsigned probeTick;
            if (!g_Pause.bIsGamePaused() && ++probeTick <= 120 && probeTick % 20 == 0)
                SelectState(probeTick / 20 - 1, false);
            states::point();""",
    )


def check_slots(trace: str) -> int:
    saved = re.findall(r"^\[states\] save (\d) result=1 bytes=(\d+)", trace, re.M)
    if [i for i, _ in saved] != list("012345") or "[states] load" in trace:
        raise ValueError("Expected one save per slot and no loads")
    before = trace.partition("[states] save 5 ")[0]
    steps = re.findall(r"^\[step\] (\d+) ", before, re.M)
    if not steps or int(steps[-1]) >= 45_000_000:
        raise ValueError("Slots not filled before the measured window")
    return sum(int(n) for _, n in saved)


def run(args: argparse.Namespace, path: Path) -> None:
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("Moh2",), fill_states) if args.states else None
    seconds = {"omaha": 180, "bunker": 95, "parity": 68}[args.scene]
    audio = 1 if args.spatial else None
    run_probe(module, path, seconds, timeout=seconds + 55, inputs=campaign_inputs(),
              prepare=(lambda card: copy_fixture(args.save, card)) if args.save else None,
              options=dict(
                  FRONTLINE_PERF=1, FE_BENCHMARK=1, FE_MISSION=1,
                  FRONTLINE_RESOLUTION=480 if args.scene == "parity" else 1440,
                  FRONTLINE_WIDESCREEN="16:10", FRONTLINE_HFR_RATE=args.hz,
                  FRONTLINE_OFFSCREEN_SIZE="2560x1600",
                  FRONTLINE_RENDERER="modern" if args.renderer == "metal" else "gx", FE_SPATIAL=audio,
                  FRONTLINE_AUDIO_LOG=audio, FRONTLINE_PARTICLES="direct" if args.cpu_particles else None,
                  FE_SECOND_STAGE=1 if args.scene == "bunker" else None,
                  FRONTLINE_NATIVE_VERIFY=1 if args.scene == "parity" else None))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--renderer", choices=("gx", "metal"), default="metal")
    p.add_argument("--hz", type=int, choices=(60, 120), default=60, help="Offscreen presentation rate only")
    p.add_argument("--scene", choices=("omaha", "bunker", "parity"), default="omaha")
    p.add_argument("--save", type=Path, help="Copy a trusted US GCI into a temporary slot A")
    p.add_argument("--read", type=Path, help="Analyze a previous log instead of launching")
    p.add_argument("--spatial", action="store_true", help="Exercise directional headphone rendering")
    p.add_argument("--states", action="store_true", help="Fill all six slots on D-Day")
    p.add_argument("--cpu-particles", action="store_true",
                   help="Use the original GX particle loop alongside Metal meshes")
    args = p.parse_args()
    if args.cpu_particles and (args.scene == "parity" or args.renderer != "metal"):
        p.error("--cpu-particles is a Metal performance control only")
    if args.states and args.scene != "omaha":
        p.error("--states requires the Omaha route")
    if args.scene == "parity" and args.renderer != "metal":
        p.error("Parity requires the Metal renderer")
    suffixes = (("card", args.save), ("spatial", args.spatial), ("states", args.states),
                ("cpu-particles", args.cpu_particles))
    label = f"{args.scene}-{args.renderer}-{args.hz}" + "".join("-" + name for name, on in suffixes if on)
    path = args.read or OUT / (label + ".log")
    try:
        if not args.read:
            run(args, path)
        trace = path.read_text(errors="replace")
        summary = analyze(trace, args.renderer, args.scene, args.hz, args.save is not None)
        check_particles = args.scene == "omaha" and args.renderer == "metal" and not args.read
        if check_particles and ("[particles] Metal instances=" in trace) == args.cpu_particles:
            raise ValueError("Unexpected particle path")
        if args.spatial:
            counts = re.findall(r"\[spatial\] (\d+) directional voices", trace)
            if not any(map(int, counts)) or "[spatial] Render failed" in trace:
                raise ValueError("Spatial mixer inactive or failed")
            summary["max_spatial_voices"] = max(map(int, counts))
        if args.states:
            summary["snapshot_bytes"] = check_slots(trace)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"{error}. Check {path}") from error
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
