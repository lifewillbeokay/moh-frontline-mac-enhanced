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


# Texture stride and the logical margin used for each HUD group.
ASPECTS = {
    "4:3": (640, 0),
    "16:10": (720, (448 * 16 / 10 - 640) / 2),
    "16:9": (800, (448 * 16 / 9 - 640) / 2),
    "21:9": (1040, (448 * 21 / 9 - 640) / 2),
}


def validate(text, scale, aa, campaign, aspect="4:3", hud="edges"):
    stride, margin = ASPECTS[aspect] if campaign else ASPECTS["4:3"]
    samples = [tuple(map(int, m)) for m in SAMPLE.findall(text)]
    drawn = [s for s in samples if s[3] and s[4]]
    expected = (1, scale, aa, stride * scale, 448 * scale)
    if len(drawn) < 2 or not all(s[:3] == expected[:3] for s in samples):
        raise ValueError("Missing rendered frames or wrong game mode / scale / AA")
    if f"[check] Metal samples={aa}" not in text:
        raise ValueError("Metal did not select the requested sample count")
    sized = [s for s in drawn if s[:5] == expected]
    if len(sized) < 2 or sized[-1][5] <= sized[0][5]:
        raise ValueError("No advancing frame counter at requested resolution")
    if campaign and margin:
        before, _, mission = text.partition("[check] opened 6_1\n")
        startup = [tuple(map(int, m)) for m in SAMPLE.findall(before)]
        original = (640 * scale, 448 * scale)
        if not any(s[3:5] == original for s in startup) or any(
            s[3] and s[3:5] != original for s in startup
        ):
            raise ValueError("Expected original framing before the mission")
        shift = 0 if hud == "center" else margin
        if f"[check] HUD margin={margin:.3f} shift={shift:.3f}" not in mission:
            raise ValueError("Wrong HUD placement in the mission")
        # Ignore any inactive period during loading and the D-Day intro.
        after_shot = mission.partition("[check] player shot\n")[2]
        states = "".join(s[-1] for s in SAMPLE.findall(after_shot))
        if not re.search("10+1", states):
            raise ValueError("Did not pause and resume on the beach")
        active = drawn[drawn.index(sized[0]) :]
        if any(s[3:5] != expected[3:5] for s in active):
            raise ValueError("Lost widescreen during the mission")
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


def validate_filter(log, af):
    samplers = re.findall(r"\[check\] sampler bin=(\d+) af=(\d+) ready=(\d+)", log)
    if any(
        int(b) not in (1, 2, 3, 4) or int(n) != af or ok != "1" for b, n, ok in samplers
    ):
        raise ValueError("Wrong sampler or failed allocation")
    if (af == 1 and samplers) or (af > 1 and not any(b == "1" for b, _, _ in samplers)):
        raise ValueError("Unexpected filtering on the world")


def campaign_inputs():
    route = ",".join(f"{n}:A" for n in range(7, 77, 3))
    route += "".join(
        f",{n}:@FORWARD+2,{n + 4}:@FIRE+0.25" for n in (85, 112, 135, 155, 175)
    )
    return route


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scale", type=int, choices=range(1, 5), default=3)
    p.add_argument(
        "--metal", action="store_true", help="Use Enhanced geometry and pacing"
    )
    p.add_argument("--anisotropy", type=int, choices=(1, 2, 4, 8, 16), default=1)
    p.add_argument(
        "--cover", action="store_true", help="Enable Enhanced enemy projectile checks"
    )
    p.add_argument("--msaa", action="store_true")
    p.add_argument("--campaign", action="store_true")
    p.add_argument("--aspect", choices=ASPECTS, default="4:3")
    p.add_argument("--hud", choices=("edges", "center"), default="edges")
    args = p.parse_args()
    if args.hud == "center" and args.aspect == "4:3":
        p.error("HUD placement needs a widescreen aspect")
    if args.aspect != "4:3" and not args.campaign:
        p.error("Widescreen starts in the campaign. Add --campaign.")
    if (args.cover or args.anisotropy > 1) and not args.campaign:
        p.error("Cover and filtering checks need --campaign")
    verify(DISC)
    aa = 4 if args.msaa else 1
    label = f"{args.scale}x-{aa}aa-" + ("campaign" if args.campaign else "boot")
    if args.aspect != "4:3":
        label += "-" + args.aspect.replace(":", "x") + "-" + args.hud
    if args.metal:
        label += "-metal"
    if args.anisotropy > 1:
        label += f"-af{args.anisotropy}"
    if args.cover:
        label += "-cover"
    path = ROOT / f"{label}.log"
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))
    }
    route = campaign_inputs()
    if args.aspect != "4:3":
        route += ",165:@PAUSE,169:@PAUSE"
        env["FRONTLINE_WIDESCREEN"] = args.aspect
        if args.hud == "center":
            env["FE_CENTER_HUD"] = "1"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp, path.open("w") as log:
        env.update(
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern" if args.metal else "gx",
            FRONTLINE_RESOLUTION=str(480 * args.scale),
            FRONTLINE_MSAA=str(aa),
            FRONTLINE_CARD_A=tmp,
            FE_SMOKE="1",
            FE_COVER=str(int(args.cover)),
            FE_ANISOTROPY=str(args.anisotropy),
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
        validate_filter(trace, args.anisotropy)
        samples, playing = validate(
            trace, args.scale, aa, args.campaign, args.aspect, args.hud
        )
    except ValueError as error:
        raise SystemExit(f"{error}. See {path}") from error
    if args.campaign:
        shots = trace.count("[check] player shot")
        print(f"On-foot movement confirmed. Player shots observed = {shots}")
    print(f"{label} passed · {samples} sized samples · {playing} in level", flush=True)


if __name__ == "__main__":
    main()
