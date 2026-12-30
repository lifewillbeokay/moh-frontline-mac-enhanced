"""Restore a real retained pose and a pending enemy fade twice on Seaside."""
import os
import subprocess
import tempfile

import body_benchmark as bodies
import mission_check as mission
from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "state-bodies"
POINT = r"""
            ++pass;
            if (pass == 2550) EnhancedQuick(false);
            if (pass == 3370 || pass == 3580) EnhancedQuick(true);
            states::point();
            if (pass == 2550 || pass == 3370 || pass == 3580)
                fprintf(stderr,"[test] pass=%d tick=%d\n",pass,testTick);
"""


def instrument(name, source):
    source = bodies.instrument(name, source, fixed=True)
    if name != "Moh2":
        return source
    source = mission.instrument(name, source)
    seaside = mission.BOOT.replace("Mission(6)", "Mission(1)").replace("Stage(2)", "Stage(1)")
    source = replace_once(source, mission.BOOT, seaside)
    source = 'extern "C" void EnhancedQuick(bool);\n' + source
    anchor = "    // The level, restarted"
    source = replace_once(source, anchor, "    int pass = 0;\n" + anchor)
    return replace_once(source, "            states::point();", POINT)


def validate(text):
    trace = bodies.STATE.findall(text)
    starts = [i for i, t in enumerate(trace) if t.startswith("tick 2551 ")]
    if len(starts) != 3 or text.count("[states] verify differences=0\n") != 2:
        raise ValueError("Expected a save and two verified restores")
    expected = trace[starts[0]:starts[0]+180]
    if not any(t.startswith("destroy ") for t in expected):
        raise ValueError("No enemy fade in the comparison window")
    if any(trace[i:i+180] != expected for i in starts[1:]):
        raise ValueError("Simulation diverged on replay")
    counts = {int(m[0]): int(m[4]) for m in bodies.COUNTS.findall(text)}
    for frame, want in ((2520, 1), (3360, 4), (3420, 1), (3540, 2), (3600, 1), (3660, 2)):
        if counts.get(frame) != want:
            raise ValueError(f"Expected {want} retained poses at frame {frame}")


def main():
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    names = ("Moh2", "input", "Soldier_object", "objcreate")
    module = build(OUT, names, instrument)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    path = OUT / "seaside.log"
    with tempfile.TemporaryDirectory(dir=OUT) as folder, path.open("w") as log:
        env.update(
            FRONTLINE_GAME_IMAGE=str(module), FRONTLINE_CARD_A=folder, FRONTLINE_MODE="classic",
            FRONTLINE_RESOLUTION="480", FRONTLINE_MSAA="1", FRONTLINE_WIDESCREEN="16:10",
            FRONTLINE_RENDERER="modern", FE_SMOKE="1", FE_BODIES="1",
            FE_MISSION="1", FE_STATE_CHECK="1",
        )
        subprocess.run([RUNNER, DISC, "73", "-", ""], env=env, stdout=log,
                       stderr=subprocess.STDOUT, timeout=110, check=True)
        if os.listdir(folder):
            raise ValueError("Unexpected card write")
    validate(path.read_text(errors="replace"))
    print("Seaside retained poses and 180 events matched on both replays")


if __name__ == "__main__":
    main()
