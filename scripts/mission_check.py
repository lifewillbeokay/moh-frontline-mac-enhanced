"""Exercise the campaign pause UI in a private game module and temporary card."""

import os
import subprocess
import tempfile
import zlib
from pathlib import Path

from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "mission-check"

# Start in Omaha Beach after shell initialization. Only the initial level
# selection is scripted directly. Retry, quit and load use the menu.
BOOT = r"""
    testRoute = !restoring && !g_Shell.field_0x18EC;
    if (testRoute) {
        g_FinalSinglePlayerController = 0;
        g_Shell.m_difficulty = 1;
        g_Shell.Set_currentMission(6);
        g_Shell.Set_currentStage(2);
        g_Shell.TurnShellOff();
    } else if (!restoring) {
        fprintf(stderr, "[test] returned to shell\n");
    }
"""

INPUT = r"""
        if (testRoute && !dev && (g_uiGameState & GAMESTATE_IN_LEVEL)) {
            static int played, paused;
            if (Playing()) {
                paused = 0;
                ++played;
                if (played == 210 || played == 285 || played == 410 || played == 500)
                    s_native[0].pressed |= NATIVE_ACTION_PAUSE;
                if (played == 480) fprintf(stderr,"[test] survived bad load\n");
            } else if (g_Pause.m_paused) {
                ++paused;
                auto press = [&](u32 action) {s_native[0].pressed |= action;};
                auto click = [&](float x,float y) {
                    float m = g_nativeWideMargin;
                    EnhancedPointer(2,x+m,y+(m ? 0:16),640+2*m,m ? 448:480);
                };
                if (played == 210) switch (paused) {
                    case 5: click(320,344); break; // Settings
                    // Repeated Left also moves the hidden profiler up past its first bin.
                    case 7: case 9: case 11: case 13: press(NATIVE_ACTION_MENU_LEFT); break;
                    case 15: press(NATIVE_ACTION_MENU_A); break;
                    case 17: press(NATIVE_ACTION_MENU_DOWN); break;
                    case 20: press(NATIVE_ACTION_MENU_LEFT); break;
                    case 25: click(404,216); break;
                    case 30: click(290,288); break; // Controller
                    case 35: press(NATIVE_ACTION_MENU_RIGHT); break;
                    case 40: click(510,180); break;
                    case 45: click(399,215); break;
                    case 50: click(508,249); break;
                    case 55: click(510,273); break;
                    case 57: press(NATIVE_ACTION_MENU_DOWN); break; // Rumble
                    case 59: press(NATIVE_ACTION_MENU_LEFT); break;
                    case 61: click(399,305); break; // Off
                    case 63: click(510,305); break;
                    case 65: case 67: case 69: press(NATIVE_ACTION_MENU_RIGHT); break;
                    case 71: click(309,335); break; // Reset controller defaults
                    case 75: press(NATIVE_ACTION_PAUSE); break; // Back, stay paused
                    case 80: click(228,320); break; // Mac Settings
                    case 85: press(NATIVE_ACTION_MENU_B); break;
                    case 90: click(302,374); break; // Quit, cancel
                    case 95: press(NATIVE_ACTION_MENU_A); break;
                    case 100: click(314,250); break; // Resume
                }
                if (played == 285) switch (paused) {
                    case 5: press(NATIVE_ACTION_MENU_DOWN); break;
                    case 10: press(NATIVE_ACTION_MENU_A); break; // Restart
                    case 15: press(NATIVE_ACTION_MENU_DOWN); break;
                    case 20: press(NATIVE_ACTION_MENU_A); break;
                }
                if (played == 410) switch (paused) {
                    case 5: click(312,294); break; // Load
                    case 10: press(NATIVE_ACTION_MENU_A); break; // default No / Back
                    case 15: click(312,294); break;
                    case 20: click(320,295); break; // Yes if valid
                    case 25: press(NATIVE_ACTION_PAUSE); break;
                    case 30: press(NATIVE_ACTION_PAUSE); break;
                }
                if (played == 500) switch (paused) {
                    case 5: click(302,374); break;
                    case 10: click(320,295); break; // Quit
                }
            }
        }
"""

TRACE = r"""
        if (m_paused) {
            float effects, music;
            SoundGetVolumes(effects, music);
            fprintf(stderr,"[menu] %d %d sub=%d volumes=%.3f,%.3f stick=%d,%d,%d,%d,%d rumble=%d\n",
                mission::page, mission::row, !!(g_Shell.field_0x218 & SHELL_SUBTITLES),
                effects, music, EnhancedStickGet(0), EnhancedStickGet(1), EnhancedStickGet(2),
                EnhancedStickGet(3), EnhancedStickGet(4), EnhancedStickGet(5));
            if (EnhancedTakeSettings()) fprintf(stderr,"[test] settings requested\n");
        }
"""


def instrument(name, source):
    def after(anchor, extra):
        nonlocal source
        source = replace_once(source, anchor, anchor + extra)

    if name == "input":
        source = (
            '#include "game/Screen.h"\n#include <stdio.h>\nextern bool testRoute;\n'
            'extern "C" void EnhancedPointer(int,float,float,float,float);\n' + source
        )
        after(
            "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);",
            INPUT,
        )
    elif name == "Pause":
        source = 'extern "C" bool EnhancedTakeSettings();\n' + source
        after("        m_studio.iSirenUpdate(frames);", TRACE)
    else:
        source = "bool testRoute;\n" + source
        source = replace_once(source, "if (!g_Shell.field_0x18EC) {", "if (false) {")
        after("    g_uiGameState |= GAMESTATE_IN_SHELL;", BOOT)
        source = replace_once(
            source, "while (!restoring) {", "while (!restoring && !testRoute) {"
        )
        after("        Gameloop_Restart();", r' fprintf(stderr,"[test] retry\n");')
        after(
            "    LoadTheGame();",
            r"""
    fprintf(stderr,"[test] level %d %d %d difficulty %d\n", restoring,
            g_Shell.Get_currentMission(),g_Shell.Get_currentStage(),g_Shell.m_difficulty);""",
        )
    return source


def gci(name, payload):
    data = bytearray(64 + 2 * 8192)
    data[:6] = b"GMFE69"
    data[8 : 8 + len(name)] = name
    data[56:58] = b"\0\2"
    data[8256 : 8256 + len(payload)] = payload
    return data


def setup(card, case):
    if case == "missing":
        return
    # A minimal big-endian profile whose Continue destination is different
    # from both the test level and the saved last-played mission.
    data = bytearray(0x18E0)
    data[:4] = bytes([1, 2, 1, 1])
    data[7], data[11], data[12], data[13] = 6, 2, 1, 1
    data[40:42] = bytes([7, 7])
    data[0x218] = 0x70
    if case == "invalid":
        data[13] = 99
    data[-4:] = zlib.crc32(data[:-4]).to_bytes(4, "big")
    if case == "corrupt":
        data[400] ^= 1
    (card / "career.gci").write_bytes(gci(b"MOHFLx003", data))
    if case == "ambiguous":
        (card / "duplicate.gci").write_bytes(gci(b"MOHFLx001", data))
    if case == "valid":
        (card / "prefs.gci").write_bytes(gci(b"MOHFLprefs", b"\3Frontline\0\0"))
        (card / "other.gci").write_bytes(gci(b"MOHFLx000", bytes(len(data))))


def validate(log, case):
    expected = [
        "[test] level 0 6 2",
        "[menu] 0 0 sub=0",
        *(f"[menu] 1 0 sub={flag}" for flag in (0, 1, 0, 1, 0, 1)),
        "[menu] 2 4 sub=1 volumes=0.833,0.833 stick=105,105,95,1,1 rumble=50",
        *(f"[menu] 2 5 sub=1 volumes=0.833,0.833 stick=105,105,95,1,1 rumble={gain}"
          for gain in (50, 25, 0, 25, 50, 75, 100)),
        "[menu] 2 6 sub=1 volumes=0.833,0.833 stick=100,100,100,0,0 rumble=50",
        "[test] settings requested",
        "[menu] 5 0",
        "[menu] 0 5",
        "[menu] 3 0",
        "[menu] 3 1",
        "[test] retry",
    ]
    if case in ("valid", "single"):
        expected += [
            "[menu] 4 0",
            "[menu] 0 2",
            "[menu] 4 0",
            "[test] level 1 1 1 difficulty 2",
            "playing=1",
        ]
        forbidden = "[test] returned to shell"
    else:
        expected += [
            "[menu] 6 0",
            "[menu] 0 2",
            "[menu] 6 0",
            "[test] survived bad load",
            "[menu] 5 1",
            "[test] returned to shell",
        ]
        forbidden = "[test] level 1"
    if (
        forbidden in log
        or "[check] player shot" in log
        or log.count("[test] retry") != 1
    ):
        raise ValueError(f"Unexpected mission transition or firing in {case}")
    for event in expected:
        _, found, log = log.partition(event)
        if not found:
            raise ValueError(f"Missing {event} in {case}")


def run(module, case):
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))
    }
    log = OUT / (case + ".log")
    with tempfile.TemporaryDirectory(dir=OUT) as folder, log.open("w") as stream:
        card = Path(folder)
        setup(card, case)

        def snapshot():
            return {f.name: f.read_bytes() for f in card.iterdir()}

        before = snapshot()
        env.update(
            FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_CARD_A=folder,
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern",
            FRONTLINE_MSAA="1",
            FRONTLINE_WIDESCREEN="4:3" if case == "missing" else "16:10",
            FRONTLINE_RESOLUTION="480",
            FE_SMOKE="1",
            FE_MISSION="1",
        )
        subprocess.run(
            [RUNNER, DISC, "20", "-", ""],
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=50,
        )
        if snapshot() != before:
            raise ValueError("Pause changed the test card")
    validate(log.read_text(errors="replace"), case)
    print(f"{case} passed, card unchanged", flush=True)


def main():
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("input", "Moh2", "Pause"), instrument)
    for case in ("valid", "single", "missing", "corrupt", "invalid", "ambiguous"):
        run(module, case)


if __name__ == "__main__":
    main()
