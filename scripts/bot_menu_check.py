"""Exercise the US Multiplayer desk entry, setup bridge and native lobby."""

import os
import re
import subprocess
import tempfile

from game_probe import build, skip_intro
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "bot-check" / "menu"

ROUTE = r"""
#include <cstdio>
#include "dolphin/pad.h"
namespace frontline { void SetPadState(int, const PADStatus&); }
extern "C" void EnhancedPointer(int, float, float, float, float);
extern "C" bool EnhancedTakeMultiplayerSetup();
extern "C" bool EnhancedLocalMultiplayer();
extern "C" bool EnhancedDuelAvailable();
extern "C" void EnhancedRequestLocal();
extern "C" void EnhancedDuelSound(int);
int deskTick;
static void TestDesk(UISInfo_t* ui) {
    if (ui != g_Shell.m_studio.m_ui || ui->activeScreen >= ui->numScreens) return;
    auto& screen = ui->screens[ui->activeScreen];
    pointer::Page page{ui, screen.data, ui->activeScreen};
    int t = ++deskTick;
    if (EnhancedTakeMultiplayerSetup()) {
        fprintf(stderr, "[setup] %d\n", t);
        EnhancedDuelSound(1);
    }
    if (t % 20 == 0) {
        fprintf(stderr, "[desk] %d %d %d %d %d %d\n", t, screen.id, page.word(0,0x74),
                EnhancedDuelAvailable(), EnhancedLocalMultiplayer(), g_inputMgr.CDeviceManager::IsReady(1));
    }
    PADStatus pad{};
    if (t == 40 && EnhancedMissionEnabled()) {
        // Click the soldiers directly from Play, without an earlier hover.
        float m = g_nativeWideMargin;
        EnhancedPointer(2, 70 + m, 100 + (m ? 0 : 16), 640 + 2*m, m ? 448 : 480);
    }
    if (t == 40 && !EnhancedMissionEnabled()) page.send(4);
    if (t == 55 && EnhancedMissionEnabled()) EnhancedDuelSound(0);
    if (t == 70 && EnhancedMissionEnabled()) EnhancedDuelSound(2);
    auto pressA = [&](int at, int port) {
        if (t != at && t != at + 6) return;
        PADStatus input{};
        if (t == at) { input.button = 0x100; input.analogA = 15; }
        frontline::SetPadState(port, input);
    };
    pressA(90, 0);
    if (t == 125 && EnhancedMissionEnabled()) EnhancedRequestLocal();
    if (t == 170) page.send(6);
    if (t == 210 && EnhancedMissionEnabled()) page.send(5);
    // F2 from Play and Local Multiplayer, then connect a second pad.
    if (t == 230 && EnhancedMissionEnabled()) EnhancedRequestLocal();
    if (t == 245 && EnhancedLocalMultiplayer()) frontline::SetPadState(1, pad);
    if (EnhancedLocalMultiplayer()) {
        pressA(280, 0);
        pressA(315, 1);
    }
}
"""


def instrument(name, source):
    if name == "Moh2":
        return skip_intro(source)
    if name == "ShellMenu":
        anchor = "void CShellMenu::PlayShellSound(int sound) {"
        return "#include <cstdio>\n" + replace_once(
            source, anchor, anchor + r"""
    extern int deskTick;
    if (m_shellOn) fprintf(stderr, "[cue] %d %d\n", deskTick, sound);""")
    anchor = "void IStudio::iSirenEventProcessFnc() {"
    return replace_once(source, anchor, ROUTE + "\n" + anchor + "\n    TestDesk(m_ui);")


def run(module, enhanced):
    title = "enhanced" if enhanced else "classic"
    log = OUT / (title + ".log")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    if enhanced:
        env["FE_MISSION"] = "1"
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(FRONTLINE_GAME_IMAGE=str(module), FRONTLINE_CARD_A=card,
                   FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern" if enhanced else "gx",
                   FRONTLINE_RESOLUTION="480", FE_SMOKE="1")
        subprocess.run([RUNNER, DISC, "9" if enhanced else "7", "-", ""], env=env,
                       stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=50)
        if os.listdir(card):
            raise ValueError("Unexpected card write")
    trace = log.read_text(errors="replace")
    setups = [int(t) for t in re.findall(r"^\[setup\] (\d+)", trace, re.M)]
    rows = {int(t): tuple(map(int, state.split()))
            for t, state in re.findall(r"^\[desk\] (\d+) (.*)$", trace, re.M)}
    cues = [(int(t), int(cue)) for t, cue in re.findall(r"^\[cue\] (\d+) (\d+)", trace, re.M)]
    if enhanced:
        if len(setups) != 2 or setups[0] != 41 or not 90 < setups[1] < 110:
            raise ValueError(f"Unexpected setup requests {setups}")
        sounds = [cue for t, cue in cues if 40 < t < 160]
        if sounds != [1, 0, 2, 1, 1]:
            raise ValueError(f"Unexpected setup and local sounds {cues}")
        expected = {80: (0, 1, 1, 0, 0), 120: (0, 1, 1, 0, 0),
                    140: (40, 1, 0, 1, 0), 200: (0, 1, 1, 0, 0),
                    220: (0, 2, 1, 0, 0), 240: (40, 1, 0, 1, 0)}
        expected[340] = (40, 1, 0, 1, 1)
        for t in (280, 315):
            if not any(t < tick < t + 15 and cue == 1 for tick, cue in cues):
                raise ValueError(f"Missing native join sound after tick {t} in {log}")
    else:
        if setups:
            raise ValueError("Unexpected setup request in Classic")
        expected = {80: (0, 1, 0, 0, 0), 120: (40, 1, 0, 0, 0), 200: (0, 1, 0, 0, 0)}
    for t, state in expected.items():
        if rows.get(t) != state:
            raise ValueError(f"{title} tick {t}: expected {state}, got {rows.get(t)} in {log}")
    print(title, "Multiplayer menu passed")


if __name__ == "__main__":
    verify(DISC)
    OUT.mkdir(exist_ok=True, parents=True)
    game = build(OUT, ("Moh2", "IStudio", "ShellMenu"), instrument)
    run(game, True)
    run(game, False)
