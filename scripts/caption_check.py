"""Check actual English voice callbacks in a private module on a temporary card."""
import argparse
import os
import re
import subprocess
import tempfile

from benchmark import measure
from body_benchmark import STATE
from game_probe import build
from mission_check import instrument as mission
from overlay import replace_once
from smoke import ROOT, RUNNER, DISC
from state_check import instrument as fixed
from verify import verify

CHECK = ROOT / "caption-check"


def probe(name, source, timing=False):
    if name == "pumhandler":
        return '#include <stdio.h>\n' + replace_once(
            source, "    if (added) captions::draw(m_pSubtitleFont);",
            r'''    if (added) {
        auto& active = captions::playing;
        static int lastHandle = -1, lastPage = -1;
        if (active.handle != lastHandle || active.page != lastPage) {
            fprintf(stderr, "[caption] patch=%d page=%d time=%.3f\n",
                    active.line->patch, active.page, active.elapsed);
            lastHandle = active.handle;
            lastPage = active.page;
        }
        captions::draw(m_pSubtitleFont);
    }''')
    if name == "input":
        return fixed(name, source)
    if timing:
        source = '#include <stdlib.h>\n' + mission(name, source)
    else:
        source = fixed(name, source)
    return replace_once(source, "    LoadTheGame();", """
    if (getenv("PROBE_TEXT")) g_Shell.field_0x218 |= SHELL_SUBTITLES;
    else g_Shell.field_0x218 &= ~SHELL_SUBTITLES;
    LoadTheGame();""")


def run(module, stage, enabled, timing=False, aspect="16:10"):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FRONTLINE_", "FE_", "PROBE_"))}
    seconds = 34 if timing else (28 if stage == "6_2" else 12)
    path = CHECK / f"{stage}-{int(enabled)}-{int(timing)}.log"
    with tempfile.TemporaryDirectory(dir=CHECK) as card, path.open("w") as log:
        env.update(FRONTLINE_GAME_IMAGE=str(module), FRONTLINE_CARD_A=card,
                   FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern",
                   FRONTLINE_RESOLUTION="1440" if timing else "480",
                   FRONTLINE_MSAA="1", FRONTLINE_WIDESCREEN=aspect, FE_SMOKE="1",
                   FE_MISSION="1", PROBE_MAP=stage, PROBE_LOADS="0")
        if enabled:
            env["PROBE_TEXT"] = "1"
        if timing:
            env.update(FRONTLINE_PERF="1", FE_BENCHMARK="1", FRONTLINE_HFR_RATE="60",
                       FRONTLINE_OFFSCREEN_SIZE="2560x1600")
        inputs = "13:@FORWARD+6,20:@FIRE+0.25,21:@FORWARD+3" if timing else ""
        subprocess.run([RUNNER, DISC, str(seconds), "-", inputs], check=True,
                       timeout=seconds + 35, env=env, stdout=log, stderr=subprocess.STDOUT)
        if os.listdir(card):
            raise ValueError("Unexpected save file")
    trace = path.read_text(errors="replace")
    if f"[test] level 0 {stage.replace('_', ' ')} difficulty" not in trace:
        raise ValueError("Wrong stage")
    events = re.findall(r"\[caption\] patch=(\d+) page=(\d+) time=(\S+)", trace)
    if not enabled and events:
        raise ValueError("Added subtitles shown while disabled")
    if enabled and stage == "6_2":
        pages = {int(page) for patch, page, _ in events if patch == "10"}
        if not pages or min(pages) != 0:
            raise ValueError("Missing captain's opening subtitle")
        print("Captain pages", sorted(pages), flush=True)
    if timing:
        print("Subtitles", enabled, measure(trace, 11, 33, 60), flush=True)
    return STATE.findall(trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", nargs="*", default=["6_2"])
    parser.add_argument("--timing", action="store_true")
    parser.add_argument("--aspect", default="16:10", choices=("16:10", "4:3"))
    args = parser.parse_args()
    verify(DISC)
    CHECK.mkdir(exist_ok=True)
    if args.timing and args.stages != ["6_2"]:
        parser.error("Timing uses the live bunker route")
    units = ("Moh2", "pumhandler") if args.timing else ("input", "Moh2", "pumhandler")
    module = build(CHECK, units, lambda name, s: probe(name, s, args.timing))
    for stage in args.stages:
        off, on = [run(module, stage, enable, args.timing, args.aspect) for enable in (False, True)]
        if not args.timing:
            n = min(len(off), len(on))
            if n < (1200 if stage == "6_2" else 250) or off[:n] != on[:n]:
                raise ValueError(f"Insufficient or divergent gameplay in {stage} ({n} samples)")
            print(stage, n, "matching updates", flush=True)


if __name__ == "__main__":
    main()
