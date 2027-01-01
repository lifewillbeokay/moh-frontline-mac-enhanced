"""Compare GPU particles to GX within the same frame while the camera turns."""

import argparse

from benchmark import COMPARE
from game_probe import DISC, ROOT, build, run_probe
from mission_check import instrument as mission
from sources import replace_once
from verify import verify

OUT = ROOT / "particle-check"


def instrument(name: str, source: str) -> str:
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


def validate(trace: str, scale: int, samples: int) -> int:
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--msaa", action="store_true")
    args = parser.parse_args()
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("Moh2", "scene", "particlesystem"), instrument)
    samples = 4 if args.msaa else 1
    path = OUT / f"omaha-{args.scale}x-{samples}aa.log"
    # Identical meshes in the two pictures. Only the particle pass can differ.
    trace = run_probe(module, path, 36, timeout=100,
                      inputs="7:@FORWARD+1,10:@FIRE+0.25,23:@FORWARD+2,26:@FIRE+0.25",
                      options=dict(
                          FRONTLINE_RESOLUTION=480 * args.scale, FRONTLINE_MSAA=samples,
                          FRONTLINE_WIDESCREEN="16:10", FRONTLINE_PERF=1, FRONTLINE_NATIVE_BINS="none",
                          FRONTLINE_NATIVE_VERIFY=1, FE_MISSION=1, FE_PREVIEW=1, FE_ANISOTROPY=16))
    copies = validate(trace, args.scale, samples)
    print(f"{copies} matching copies at {args.scale}× with {samples} sample(s)")


if __name__ == "__main__":
    main()
