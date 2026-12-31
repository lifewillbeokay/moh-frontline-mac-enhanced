"""Exercise the real frame boundary in a private module with a disposable card."""
import argparse
import os
import re
import subprocess
import tempfile

from body_benchmark import PLAYER, STATE
from game_probe import build
from mission_check import BOOT, instrument as mission
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "state-check"
STAGES = [
    f"{mission}_{stage}"
    for mission, count in enumerate((4, 3, 3, 3, 4, 2), 1)
    for stage in range(1, count + 1)
]
INPUT = """
        extern int testTick;
        if (dev == 0 && testTick > 0) {
            s_native[dev] = {};
            if (testTick < 135 && testTick % 15 == 0 && g_Pause.field_0x88 == 3)
                s_native[dev].pressed = NATIVE_ACTION_MENU_A;
            if (testTick > 185 && testTick < 275) s_native[dev].held = NATIVE_ACTION_FORWARD;
            if (testTick > 220 && testTick < 229) s_native[dev].held |= NATIVE_ACTION_FIRE;
            if (testTick >= 210 && testTick < 222) s_native[dev].lookRight = 0.012f;
        }
"""
ROUTE = r"""
            ++visit;
            if (checks && visit == 60) EnhancedQuick(true);
            if (checks && visit == 180) EnhancedQuick(false);
            if (checks && visit >= 300 && visit <= 300 + 6 * (checks - 1) && (visit - 300) % 6 == 0)
                EnhancedQuick(true);
            states::point();
            if (visit == 300 + 6 * (checks - 1) + 90)
                fprintf(stderr,"[probe] continued tick=%d\n",testTick);
"""


def instrument(name, source):
    if name == "input":
        anchor = "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);"
        return replace_once(source, anchor, anchor + INPUT)
    source = mission(name, source)
    source = '#include <stdlib.h>\nextern "C" void EnhancedQuick(bool);\n' + source
    source = replace_once(source, "MathFunSRandom(OSGetTick());", "MathFunSRandom(12345);")
    anchor = "static void GameLoop() {\n    float dt = GetFrameDelta();"
    source = replace_once(source, anchor, PLAYER + anchor + "\n    ++testTick;\n    dt = 1.0f;")
    source = replace_once(source, "    g_scene.Update(dt);", "    g_scene.Update(dt);\n    TestPlayer();")
    boot = BOOT
    for field, before, offset in (("Mission", 6, 0), ("Stage", 2, 2)):
        boot = replace_once(
            boot,
            f"g_Shell.Set_current{field}({before});",
            f'g_Shell.Set_current{field}(atoi(getenv("PROBE_MAP") + {offset}));',
        )
    source = replace_once(source, BOOT, boot)
    source = replace_once(source, "    // The level, restarted", """    int visit = 0;
    const int checks = atoi(getenv("PROBE_LOADS"));
    // The level, restarted""")
    return replace_once(source, "            states::point();", ROUTE)


def run(module, stage, loads, *, enhanced=True, spatial=False, duration=12):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    suffix = "-spatial" if spatial else ""
    path = OUT / f"{stage}-{loads}-{int(enhanced)}{suffix}.log"
    with tempfile.TemporaryDirectory(dir=OUT) as directory, path.open("w") as log:
        env.update(
            FRONTLINE_CARD_A=directory, FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern", FRONTLINE_RESOLUTION="480",
            FRONTLINE_MSAA="1", FE_SMOKE="1", FE_STATE_CHECK="1", FE_BODIES="1",
            PROBE_MAP=stage, PROBE_LOADS=str(loads),
        )
        if enhanced:
            env["FE_MISSION"] = "1"
        if spatial:
            env.update(FE_SPATIAL="1", FRONTLINE_AUDIO_LOG="1")
        seconds = duration + loads // 4
        subprocess.run([RUNNER, DISC, str(seconds), "-", ""], env=env, stdout=log,
                       stderr=subprocess.STDOUT, timeout=seconds + 30, check=True)
        if os.listdir(directory):
            raise ValueError("Unexpected card write")
    text = path.read_text(errors="replace")
    if spatial:
        counts = re.findall(r"\[spatial\] (\d+) directional voices", text)
        if not counts or "Render failed" in text:
            raise ValueError(f"Missing spatial render in {stage}")
        if stage == "1_1" and "[check] player shot" not in text:
            raise ValueError("Missing successful shot on Seaside")
        peak = max(map(int, counts))
        if stage == "6_2" and not peak:
            raise ValueError("No directional effects in the bunker")
        print(stage, "peak directional voices", peak, flush=True)
    return validate(text, stage, loads if enhanced else 0)


def validate(text, stage, n):
    if f"[test] level 0 {stage.replace('_', ' ')} difficulty" not in text:
        raise ValueError(f"Wrong stage for {stage}")
    if text.count("[states] save 0 result=1") != int(n > 0):
        raise ValueError(f"Unexpected snapshot count in {stage}")
    if text.count("[states] verify differences=0\n") != n or text.count("[states] load 0 result=1") != n:
        raise ValueError(f"Unexpected restore count in {stage}")
    if "[probe] continued" not in text or "result=-1" in text:
        raise ValueError(f"No continuation in {stage}")
    trace = STATE.findall(text)
    if n:
        indices = [i for i, s in enumerate(trace) if s.startswith("tick 181 ")]
        if len(indices) != n + 1:
            raise ValueError(f"Wrong number of visits in {stage}")
        original = trace[indices[0]:indices[0]+75]
        if len(original) != 75 or trace[indices[-1]:indices[-1]+75] != original:
            raise ValueError(f"Simulation diverged in {stage}")
    return trace


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--loads", type=int, default=1)
    p.add_argument("--all", action="store_true", help="Check every stage opening")
    p.add_argument("--spatial", action="store_true", help="Compare with headphone rendering enabled")
    p.add_argument("--compare", action="store_true", help="Replay with shortcuts disabled")
    p.add_argument("stages", nargs="*", default=["6_2"])
    args = p.parse_args()
    if not 1 <= args.loads <= 100 or any(stage not in STAGES for stage in args.stages):
        p.error("Use 1–100 loads and a campaign stage such as 6_1")
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("input", "Moh2"), instrument)
    for stage in STAGES if args.all else args.stages:
        trace = run(module, stage, args.loads, duration=20 if args.spatial else 12)
        if args.spatial:
            headphones = run(module, stage, args.loads, spatial=True, duration=20)
            common = min(len(trace), len(headphones))
            if common < 600:
                raise ValueError(f"Only {common} common updates in {stage}")
            if trace[:common] != headphones[:common]:
                raise ValueError(f"Gameplay mismatch with headphone rendering in {stage}")
            print(stage, common, "matching updates with spatial audio", flush=True)
        if args.compare:
            control = run(module, stage, 1, enhanced=False)
            # Compare the first pass, including time *after* saving.
            initial = [s for s in trace if int(s.split()[1]) <= 300]
            end = next(i for i, s in enumerate(initial) if s.startswith("tick 300 ")) + 1
            if initial[:end] != control[:end]:
                raise ValueError(f"Gameplay changed before loading in {stage}")
        print(stage, "loads", args.loads, "verified", flush=True)


if __name__ == "__main__":
    main()
