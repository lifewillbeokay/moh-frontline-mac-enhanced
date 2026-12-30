"""Drive the Enhanced pause menu, save six positions and revisit them in one level."""
import argparse
import os
import re
import subprocess
import tempfile

import mission_check as mission
from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "slot-check"

# The loop counter on the game stack survives loads. visit in the module
# records which frame actually came back, even for two paused frames.
CONTROLS = r"""
        extern int visit;
        if (testRoute && !dev && (g_uiGameState & GAMESTATE_IN_LEVEL)) {
            auto press = [](u32 bit) { s_native[0].pressed |= bit; };
            auto click = [](float y) {
                float m = g_nativeWideMargin;
                EnhancedPointer(2,320+m,y+(m ? 0:16),640+2*m,m ? 448:480);
            };
            switch (visit) {
                case 180: press(NATIVE_ACTION_PAUSE); break;
                case 240: click(319); break; // Save States
                case 255: click(292); break; // Load State
                case 265: click(181); break; // empty
                case 280: press(NATIVE_ACTION_MENU_B); break;
                case 290: press(NATIVE_ACTION_MENU_UP); break;
                case 300: press(NATIVE_ACTION_MENU_A); break; // Save State
                case 310: press(NATIVE_ACTION_MENU_DOWN); break;
                case 315: press(NATIVE_ACTION_MENU_A); break; // Slot 1
                case 325: click(216); break;
                case 335: click(251); break;
                case 345: click(286); break;
                case 355: click(321); break;
                case 430: click(181); break;
                case 445: press(NATIVE_ACTION_MENU_A); break; // don't overwrite
                case 455: click(216); break;
                case 465: press(NATIVE_ACTION_MENU_DOWN); break;
                case 470: press(NATIVE_ACTION_MENU_A); break; // replace Slot 2
                case 480: press(NATIVE_ACTION_MENU_B); break;
                case 485: press(NATIVE_ACTION_MENU_B); break;
                case 490: click(344); break; // Settings
                case 495: press(NATIVE_ACTION_MENU_A); break; // Subtitles on
                case 500: press(NATIVE_ACTION_MENU_B); break;
                case 825: press(NATIVE_ACTION_PAUSE); break;
                case 835: click(268); break; // restart
                case 845: click(295); break; // yes
                case 960: press(NATIVE_ACTION_PAUSE); break;
                case 975: click(375); break; // quit
                case 985: click(295); break;
            }
            if (visit >= 510 && visit < 760) {
                int n = (visit - 510) / 50 + 1;
                switch ((visit - 510) % 50) {
                    case 0: click(319); break;
                    case 8: click(292); break;
                    case 16: click(146 + 35*n); break;
                    case 24: press(NATIVE_ACTION_MENU_DOWN); break;
                    case 30: press(NATIVE_ACTION_MENU_A); break;
                }
            }
        }
"""
POINT = r"""
            if (cycle == 140) EnhancedQuick(false);
            if (cycle == 770 || cycle == 910) EnhancedQuick(true);
            states::point();
            if (cycle != visit || cycle == 405 || cycle == 272 || cycle == 450)
                fprintf(stderr,"[slot] visit=%d now=%d pause=%d subtitles=%d stamp=%d,%d,%d,%d,%d,%d\n",
                    cycle,visit,!!g_Pause.m_paused,!!(g_Shell.field_0x218 & SHELL_SUBTITLES),
                    FEStateStamp(0), FEStateStamp(1), FEStateStamp(2), FEStateStamp(3), FEStateStamp(4), FEStateStamp(5));
"""


def instrument(name, source):
    source = mission.instrument(name, source)
    if name == "input":
        return replace_once(source, mission.INPUT, CONTROLS)
    if name == "Pause":
        return source
    source = 'int visit;\nextern "C" void EnhancedQuick(bool);\n' + source
    source = replace_once(source, "    // The level, restarted",
                          "    int cycle = 0;\n    // The level, restarted")
    source = replace_once(source, "            GameLoop();",
                          "            visit = ++cycle;\n            GameLoop();")
    source = replace_once(source, "            states::point();", POINT)
    anchor = 'fprintf(stderr, "[test] returned to shell\\n");'
    return replace_once(source, anchor, anchor + r"""
        for (int i=0; i<6; ++i) fprintf(stderr,"[clear] %d %d\n",i,FEStateStamp(i));""")


def validate(text):
    expected = [(540, 315), (590, 470), (640, 335), (690, 345), (740, 355),
                (770, 140), (910, 140)]
    visits = re.findall(r"\[slot\] visit=(\d+) now=(\d+) pause=(\d) subtitles=(\d) stamp=(.*)", text)
    loaded = [(int(a), int(b)) for a, b, *_ in visits if a != b]
    if loaded != expected or text.count("[states] verify differences=0\n") != len(expected):
        raise ValueError(f"Unexpected restores {loaded}")
    full = [row[-1] for row in visits if row[0] == "405"]
    if len(full) != 1 or len(full[0].split(",")) != 6 or "-1" in full[0]:
        raise ValueError("Missing timestamp")
    for a, b, pause, subtitles, _ in visits:
        if a != b and (subtitles != "1" or int(pause) != (int(a) < 770)):
            raise ValueError(f"Pause or live settings changed on load {a}")
    if re.findall(r"\[states\] save (\d) result=1", text) != list("0123452"):
        raise ValueError("Empty load, cancelled overwrite or slot selection failed")
    if "[test] retry" not in text or text.count("[clear]") != 6:
        raise ValueError("Missing retry or exit")
    for i in range(6):
        if f"[clear] {i} -1" not in text:
            raise ValueError(f"Slot {i} survived exit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wide", action="store_true")
    parser.add_argument("--dump", action="store_true", help="Local frames for menu inspection")
    args = parser.parse_args()
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("Moh2", "input", "Pause"), instrument)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    name = "wide" if args.wide else "standard"
    path = OUT / (name + ".log")
    frames = OUT / name
    if args.dump:
        frames.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as folder, path.open("w") as log:
        env.update(
            FRONTLINE_MODE="classic", FRONTLINE_RESOLUTION="480",
            FRONTLINE_CARD_A=folder, FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_RENDERER="modern", FRONTLINE_MSAA="1",
            FRONTLINE_WIDESCREEN="16:10" if args.wide else "4:3",
            FE_SMOKE="1", FE_MISSION="1", FE_STATE_CHECK="1", FE_BODIES="1",
        )
        subprocess.run([RUNNER, DISC, "25", frames if args.dump else "-", ""],
                       env=env, stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True)
        if os.listdir(folder):
            raise ValueError("Card A changed")
    validate(path.read_text(errors="replace"))
    print(name, "six slots, overwrite, settings, retry, exit and card checks passed")


if __name__ == "__main__":
    main()
