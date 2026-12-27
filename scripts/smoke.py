"""Exercise local Metal output without touching a player's card or writing images."""

import argparse
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

from verify import verify

ROOT = Path(__file__).resolve().parents[1] / ".build"
DISC = ROOT / "local/disc"
RUNNER = ROOT / "mac/apps/headless/frontline_headless"
SAMPLE = re.compile(
    r"\[check\] classic=(\d+) scale=(\d+) aa=(\d+) frame=(\d+)x(\d+) visible=(\d+) playing=(\d+)"
)


def walked(text):
    # World coordinates change on the landing craft even with no input.
    # Compare positions within a single forward hold, off scripted paths.
    start = None
    for line in text.splitlines():
        if line == "[check] fire":
            start = None
        if not line.startswith("[check] forward xy="):
            continue
        probe = re.fullmatch(
            r"\[check\] forward xy=(-?[\d.]+),(-?[\d.]+) attached=0 path=0", line
        )
        if not probe:
            start = None
            continue
        point = tuple(map(float, probe.groups()))
        if start is None:
            start = point
        elif math.dist(start, point) > 0.1:
            return True
    return False


def validate(text, scale, aa, campaign):
    samples = [tuple(map(int, m)) for m in SAMPLE.findall(text)]
    drawn = [s for s in samples if s[3] and s[4]]
    expected = (1, scale, aa, 640 * scale, 448 * scale)
    if len(drawn) < 2 or not all(s[:3] == expected[:3] for s in samples):
        raise ValueError("Missing rendered frames or wrong game mode / scale / AA")
    if f"[check] Metal samples={aa}" not in text:
        raise ValueError("Metal did not select the requested sample count")
    sized = [s for s in drawn if s[:5] == expected]
    if len(sized) < 2 or sized[-1][5] <= sized[0][5]:
        raise ValueError("No advancing frame counter at requested resolution")
    if campaign:
        if not any(s[-1] for s in sized):
            raise ValueError(
                "Did not observe an unpaused level at requested resolution"
            )
        mission = text.partition("[check] opened 6_1\n")[2]
        if not mission or "[check] forward\n" not in mission:
            raise ValueError("Missing the opening mission or in-game forward input")
        if not walked(mission):
            raise ValueError("No on-foot movement during forward input")
        fired = mission.partition("[check] fire\n")[2]
        if "[check] player shot\n" not in fired:
            raise ValueError("No player shot after fire input")
    return len(sized), sum(s[-1] for s in sized)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scale", type=int, choices=range(1, 5), default=3)
    p.add_argument("--msaa", action="store_true")
    p.add_argument("--campaign", action="store_true")
    args = p.parse_args()
    verify(DISC)
    aa = 4 if args.msaa else 1
    label = f"{args.scale}x-{aa}aa-" + ("campaign" if args.campaign else "boot")
    path = ROOT / f"{label}.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith("FRONTLINE_")}
    route = ",".join(f"{n}:A" for n in range(7, 77, 3))
    route += "".join(
        f",{n}:@FORWARD+2,{n + 4}:@FIRE+0.25" for n in (85, 112, 135, 155, 175)
    )
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp, path.open("w") as log:
        env.update(
            FRONTLINE_MODE="classic",
            FRONTLINE_RESOLUTION=str(480 * args.scale),
            FRONTLINE_MSAA=str(aa),
            FRONTLINE_CARD_A=tmp,
            FE_SMOKE="1",
        )
        run = subprocess.run(
            [
                RUNNER,
                DISC,
                "185" if args.campaign else "8",
                "-",
                route if args.campaign else "",
            ],
            check=False,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=240,
        )
    if run.returncode:
        raise SystemExit(f"{label} failed with {run.returncode}. See {path}")
    trace = path.read_text(errors="replace")
    try:
        samples, playing = validate(trace, args.scale, aa, args.campaign)
    except ValueError as error:
        raise SystemExit(f"{error}. See {path}") from error
    if args.campaign:
        shots = trace.count("[check] player shot")
        print(f"On-foot movement confirmed. Player shots observed = {shots}")
    print(f"{label} passed · {samples} sized samples · {playing} in level", flush=True)


if __name__ == "__main__":
    main()
