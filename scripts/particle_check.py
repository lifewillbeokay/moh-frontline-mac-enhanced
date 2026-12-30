"""Compare GPU particles to GX within the same frame while the camera turns."""

import argparse
import os
import subprocess
import tempfile

from benchmark import COMPARE
from game_probe import build
from mission_check import instrument as mission
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "particle-check"


def instrument(name, source):
    if name == "Moh2":
        return replace_once(mission(name, source), "MathFunSRandom(OSGetTick());", "MathFunSRandom(12345);")
    if name == "scene":
        # Provide unsampled mouse motion just as the view is latched.
        prefix = "namespace frontline {void AddMouseLook(int,float,float);}\n"
        return prefix + replace_once(
            source, "        NativeFrameView(view,",
            """        static int sample;
        ++sample;
        frontline::AddMouseLook(0, sample & 1 ? -.015f : .015f, sample & 2 ? -.006f : .006f);
        NativeFrameView(view,""",
        )
    anchor = '    #include "ParticleInput.hpp"'
    return '#include <stdio.h>\n' + replace_once(
        source, anchor, anchor + r"""
    static unsigned verifiedTurns;
    if (submitted == particles::Compare && emitter.preview && ++verifiedTurns == 300)
        fprintf(stderr, "[particles] turned 300 emitters\n");""",
    )


def validate(trace, scale, samples):
    markers = (
        "[check] opened 6_2",
        "[particles] turned 300 emitters",
        f"scale={scale} aa={samples} frame={720*scale}x{448*scale}",
    )
    if any(marker not in trace for marker in markers):
        raise ValueError("Expected a turning camera and GPU particles on Omaha Beach")
    totals = COMPARE.findall(trace)
    if not totals or int(totals[-1][0]) < 300 or totals[-1][1] != "0" or "[nativeverify] copy " in trace:
        raise ValueError("Missing or mismatched framebuffer comparisons")
    return int(totals[-1][0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--msaa", action="store_true")
    args = parser.parse_args()
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("Moh2", "scene", "particlesystem"), instrument)
    samples = 4 if args.msaa else 1
    path = OUT / f"omaha-{args.scale}x-{samples}aa.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    with tempfile.TemporaryDirectory(dir=OUT) as card, path.open("w") as log:
        env.update(
            FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module), FRONTLINE_MODE="classic",
            FRONTLINE_RESOLUTION=str(480 * args.scale), FRONTLINE_MSAA=str(samples),
            FRONTLINE_WIDESCREEN="16:10", FRONTLINE_RENDERER="modern", FRONTLINE_PERF="1",
            # Identical meshes in the two pictures. Only the particle pass can differ.
            FRONTLINE_NATIVE_BINS="none", FRONTLINE_NATIVE_VERIFY="1",
            FE_SMOKE="1", FE_MISSION="1", FE_PREVIEW="1", FE_ANISOTROPY="16",
        )
        subprocess.run(
            [RUNNER, DISC, "36", "-", "7:@FORWARD+1,10:@FIRE+0.25,23:@FORWARD+2,26:@FIRE+0.25"],
            stdout=log, stderr=subprocess.STDOUT, env=env, check=True, timeout=100,
        )
    copies = validate(path.read_text(errors="replace"), args.scale, samples)
    print(f"{copies} matching copies at {args.scale}× with {samples} sample(s)")


if __name__ == "__main__":
    main()
