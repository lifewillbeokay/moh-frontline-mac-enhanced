"""Measure Metal drawable presentation in a real, scripted Enhanced window."""

import argparse
import json
import math
import os
import plistlib
import shutil
import subprocess
import tempfile
import time
from itertools import pairwise
from pathlib import Path

from benchmark import NTSC, check_slots, fill_states, measure, percentile
from game_probe import DISC, ROOT, build
from smoke import campaign_inputs, walked
from verify import verify

OUT = ROOT / "window"


def run(path: Path, seconds: int = 186) -> None:
    verify(DISC)
    source = ROOT / "mac/apps/macos/Frontline Rewritten.app"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_"))}
    env.update(
        FRONTLINE_DISC=str(DISC),
        FRONTLINE_INPUT=campaign_inputs(),
        FE_SMOKE="1",
        FE_WINDOW_TRACE="1",
        FRONTLINE_PERF="1",
    )
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        work = Path(temp)
        app = work / "Frontline Window Check.app"
        shutil.copytree(source, app)
        info = app / "Contents/Info.plist"
        config = plistlib.loads(info.read_bytes())
        config["CFBundleIdentifier"] = "io.github.lifewillbeokay.FrontlineWindowCheck"
        info.write_bytes(plistlib.dumps(config))
        module = build(work, ("Moh2",), fill_states)
        shutil.copyfile(module, app / "Contents/Frameworks/FrontlineGame.so")
        subprocess.run(["codesign", "--force", "-s", "-", app], check=True)
        card = work / "card"
        card.mkdir()
        exe = app / "Contents/MacOS" / config["CFBundleExecutable"]
        args = [
            exe, "-memoryCard", card,
            "-internalScale", "3", "-campaignAspect", "16:10",
            "-metalMeshes", "YES", "-multisampling", "NO",
            "-pauseInBackground", "NO", "-persistentBodies", "NO",
            "-anisotropy", "1", "-showFrameRate", "NO",
        ]
        with path.open("w") as log, subprocess.Popen(
            args, stdout=log, stderr=subprocess.STDOUT, env=env
        ) as process:
            try:
                # A bundle launched from the terminal can open behind another
                # window. Activate this instance after AppKit has registered it.
                end = time.monotonic() + seconds
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Window failed to launch")
                    if "[window]" in path.read_text(errors="replace"):
                        break
                    time.sleep(0.1)
                else:
                    raise RuntimeError("No Metal window")
                subprocess.run(["open", app], check=True)
                process.wait(timeout=max(0, end - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass  # End the private test window after the scripted route.
            else:
                raise RuntimeError("Window closed before the end of the route")
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)


def presentations(trace: str, start: int = 45, stop: int = 180) -> dict[str, object]:
    """Join asynchronous Metal replies by submission order. Never count a zero timestamp."""
    low, high = start * 1_000_000, stop * 1_000_000
    steps, screens = [], []
    for line in trace.splitlines():
        if line.startswith("[step] ") and low <= int(line.split()[1]) < high:
            steps.append(line)
        if line.startswith("[screen] "):
            serial, begin, target, actual, latch, black, *_ = map(int, line.split()[1:])
            screens.append((serial, begin, target, actual, latch, black))
    screens.sort()
    window = [r for r in screens if low <= r[1] < high]
    if not window or any(b[0] != a[0] + 1 for a, b in pairwise(window)):
        raise ValueError("Incomplete Metal presented-handler trace")
    shown = [r for r in screens if r[3] and low <= r[3] < high]
    if not shown or shown[0][3] - low > 25_000 or high - shown[-1][3] > 25_000:
        raise ValueError("No sustained Metal presentation. Keep the test window visible.")
    events = [f"[show] {t} {frame} {black}" for _, _, _, t, frame, black in shown]
    stats = measure("\n".join(steps + events), start, stop, 60)
    times = [int(row.split()[1]) for row in steps]
    intervals = [(b - a) / 1000 for a, b in pairwise(times)]
    # A 60 Hz panel must repeat roughly one frame per 1,001 refreshes.
    # Every game frame still needs to arrive in order. Check the panel's
    # interval too, since a missed refresh can hide behind a good average.
    gaps = [b[3] - a[3] for a, b in pairwise(shown)]
    missed = sum(max(0, round(gap * 60 / 1e6) - 1) for gap in gaps)
    dropped = sum(row[3] == 0 for row in window)
    skipped = sum(max(0, b[4] - a[4] - 1) for a, b in pairwise(shown))
    allowed = math.ceil(max(0, stats["callbacks_hz"] - NTSC) * (stop - start))
    locked = (
        not any((dropped, skipped, missed, stats["combined_steps"]))
        and stats["ticks"] == stats["retraces"]
        and stats["repeats"] <= allowed
        and stats["max_ms"] < 35
    )
    report = dict(stats)
    report.update(
        presented=len(shown), presented_hz=report.pop("callbacks_hz"),
        dropped=dropped, skipped_ids=skipped, missed_refreshes=missed, locked=locked,
        update_p99_ms=percentile(intervals, 99), update_max_ms=max(intervals),
        target_error_p99_ms=percentile([abs(r[3] - r[2]) / 1000 for r in shown], 99),
    )
    return report


def analyze(trace: str) -> dict[str, object]:
    check_slots(trace)
    mission = trace.partition("[check] opened 6_1\n")[2]
    if not walked(mission) or "[check] player shot" not in mission.partition("[check] fire\n")[2]:
        raise ValueError("Missing movement or firing on foot")
    for marker in ("[bench] meshes=1 lighting=0 replay=0", "[check] Metal samples=1",
                   "scale=3 vi=720x448 playing=1"):
        if marker not in trace:
            raise ValueError(f"Missing {marker}")
    return presentations(trace)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read", type=Path, help="Analyze a saved window trace")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    path = args.read or OUT / "presented.log"
    if not args.read:
        run(path)
    try:
        result = analyze(path.read_text())
    except ValueError as error:
        raise SystemExit(f"Invalid window test: {error}") from error
    print(json.dumps(result, indent=2))
    if not result["locked"]:
        raise SystemExit("The window missed the original cadence")


if __name__ == "__main__":
    main()
