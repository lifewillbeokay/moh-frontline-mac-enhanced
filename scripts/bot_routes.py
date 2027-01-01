"""Exercise a street corner and the 7_1 tower with the real controller and collision code."""

import os
import subprocess
import tempfile

from game_probe import build, skip_intro
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "bot-check" / "routes"


def instrument(name, source):
    if name == "Moh2":
        source = replace_once(source, "MathFunSRandom(OSGetTick());", "MathFunSRandom(12345);")
        source = skip_intro(source)
        source = replace_once(source, "int main() {", """
extern "C" bool EnhancedDuelAvailable();
extern "C" void EnhancedRequestDuel();
extern "C" void EnhancedSetBotSkill(int, int);
int main() {""")
        return replace_once(source, "        EnhancedDuelMenu();", """
        if (EnhancedDuelAvailable()) {
            EnhancedSetBotSkill(1, getenv("FE_TOWER") ? 1 : 0);
            EnhancedRequestDuel();
        }
        EnhancedDuelMenu();""")
    if name == "propdat":
        # Place player one on the highest platform and use the nearby street
        # spawn for player two. Never patch player movement or the disc.
        anchor = "        CreateObject(start, 0xFFFF, ADDR_TO_PTR(void, player));"
        return "#include <cstdlib>\n" + replace_once(source, anchor, """
        if (getenv("FE_TOWER")) {
            auto* p = start->m_data->m_position;
            p[0] = player ? 31.45f : 25.08f;
            p[1] = player ? 45.97f : 41.60f;
            p[2] = player ? -1.62f : 10.f;
        }
""" + anchor)
    header = (ROOT / "src/FrontlineDecompiled/src/game/BotScene.hpp").read_text()
    anchor = "    if (!alive || bot->m_climbing) cover.finish();"
    header = replace_once(header, anchor, r"""
    static int previous = -1;
    int event = (int)cover.phase + (int)climb.phase * 10 + climb.level * 100;
    if (event != previous) {
        previous = event;
        fprintf(stderr, "[route] floor=%d attached=%d ground=%d z=%.2f cover=%d visible=%d kills=%d\n",
                climb.level, bot->m_climbing, bot->m_onGround, b[2], cover.phase, visible,
                g_Shell.m_mpStats[1].m_score);
    }
""" + anchor)
    return "#include <cstdio>\n" + replace_once(source, '#include "BotScene.hpp"', header)


def check(module, tower):
    label = "tower" if tower else "corner"
    path = OUT / (label + ".log")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_"))}
    if tower:
        env["FE_TOWER"] = "1"
    with tempfile.TemporaryDirectory(dir=OUT) as card, path.open("w") as stream:
        env.update(FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module), FE_SMOKE="1", FE_MISSION="1",
                   FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern", FRONTLINE_RESOLUTION="480")
        seconds = 40 if tower else 24
        subprocess.run([RUNNER, DISC, str(seconds), "-", ""], env=env, stdout=stream,
                       stderr=subprocess.STDOUT, timeout=seconds * 4 + 30, check=True)
        if os.listdir(card):
            raise ValueError("Unexpected card write")
    trace = path.read_text(errors="replace")
    events = (
        ["floor=0 attached=1", "floor=1 attached=0 ground=1 z=2.", "floor=1 attached=1",
         "floor=2 attached=0 ground=1 z=5.", "floor=2 attached=1", "floor=3 attached=0 ground=1 z=9.",
         "kills=1", "floor=3 attached=1", "floor=0 attached=0 ground=1 z=-2."]
        if tower else
        ["cover=1 visible=1", "cover=2 visible=0", "cover=3 visible=0", "cover=0 visible=1", "[check] player shot"]
    )
    for event in events:
        _, found, trace = trace.partition(event)
        if not found:
            raise ValueError(f"Missing {label} event {event}, see {path}")
    print(label, "passed", flush=True)


if __name__ == "__main__":
    verify(DISC)
    OUT.mkdir(exist_ok=True, parents=True)
    game = build(OUT, ("scene", "propdat", "Moh2"), instrument)
    check(game, True)
    check(game, False)
