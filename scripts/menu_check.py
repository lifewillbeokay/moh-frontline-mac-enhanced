"""Drive the pointer bridge against the actual US menu scripts, using a private card."""

import os
import re
import subprocess
import tempfile

from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "menu-check"

ROUTE = r"""
#include <stdio.h>
extern "C" void EnhancedPointer(int,float,float,float,float);
static void TestPointer(UISInfo_t* ui) {
    static int tick, previous = -1;
    if (ui->activeScreen >= ui->numScreens) return;
    auto* s = &ui->screens[ui->activeScreen];
    int id = ui == g_Pause.m_studio.m_ui ? 100 : s->id;
    pointer::Page page{ui,s->data,ui->activeScreen};
    if (id != previous) {
        fprintf(stderr,"[page] %d\n",id);
        previous = id;
    }
    int step = ++tick;
    if (step % 20 == 0) {
        fprintf(stderr,"[test] %d %d %d %d %d",step,id,page.word(0,0x70),page.word(0,0x74),page.word(0,0x7c));
        if (id == 38) fprintf(stderr," %d %d",page.word(2,0x7c),page.word(3,0xa0));
        if (id == 100) fprintf(stderr," %d %d %d %d",page.enabled(1),page.word(1,0x74),page.enabled(5),page.word(5,0x70));
        fprintf(stderr,"\n");
    }
    auto mouse = [&](int kind,float x,float y) {
        float m = g_nativeWideMargin;
        EnhancedPointer(kind,x+m,y+(m ? 0:16),640+2*m,m ? 448:480);
    };
    switch (step) {
    case 30: mouse(2,609,408); break; // empty area
    case 60: mouse(1,455,70); break;
    case 100: mouse(5,595,200); break; // wheel to gallery
    case 140: mouse(2,70,205); break;
    case 210: mouse(1,264,220); break;
    case 250: mouse(3,308,300); break;
    case 330: mouse(2,270,220); break;
    case 405: mouse(2,155,106); break;
    case 485: mouse(2,245,156); break;
    case 565: mouse(1,335,185); break;
    case 605: mouse(2,335,185); break;
    case 685: mouse(1,461,189); break;
    case 720: mouse(2,129,181); break;
    case 795: mouse(2,303,239); break;
    }
    if (id == 100) {
        static int time;
        switch (++time) {
        case 55: mouse(1,549,369); break;
        case 85: mouse(2,549,369); break;
        case 139: mouse(2,392,253); break;
        case 204: mouse(2,105,369); break;
        }
    }
}
"""


def instrument(name, source):
    if name == "IStudio":
        anchor = "void IStudio::iSirenEventProcessFnc() {"
        return replace_once(
            source, anchor, ROUTE + "\n" + anchor + "\n    TestPointer(m_ui);"
        )
    if name == "input":
        anchor = "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);"
        return replace_once(
            source,
            anchor,
            anchor
            + r"""
        static int played;
        if (dev == 0 && Playing() && ++played == 310)
            s_native[0].pressed |= NATIVE_ACTION_PAUSE;
""",
        )
    return replace_once(source, "if (!g_Shell.field_0x18EC) {", "if (false) {")


def validate(log):
    pages = re.findall(r"^\[page\] (\d+)$", log, re.MULTILINE)
    if pages != ["0", "1", "0", "38", "10", "39", "100"]:
        raise ValueError(f"Unexpected menu route {pages}")
    rows = {
        int(t): tuple(map(int, values.split()))
        for t, values in re.findall(r"^\[test\] (\d+) (.*)$", log, re.MULTILINE)
    }
    # Check original script values after each move, including cancel at
    # the abort dialog. No injected controller input beyond opening Pause.
    expected = {
        40: (0, 1, 2, 0),
        80: (0, 1, 4, 0),
        120: (0, 1, 5, 0),
        220: (1, 1, 2, 1),
        360: (38, 1, 0, 1, 1, 0),
        440: (38, 1, 0, 1, 0, 1),
        580: (10, 2, 1, 6),
        700: (39, 1, 1, 1),
        760: (39, 1, 0, 0),
        860: (100, 1, 1, 1, 1, 1, 0, 0),
        900: (100, 1, 1, 1, 0, 1, 1, 1),
        960: (100, 1, 1, 1, 1, 0, 0, 1),
    }
    for tick, state in expected.items():
        if rows.get(tick) != state:
            raise ValueError(f"Unexpected selection at {tick}: {rows.get(tick)}")
    samples = re.findall(
        r"^\[check\] classic=1 .*frame=720x448 .*playing=(\d)$", log, re.MULTILINE
    )
    if (
        not samples
        or "0" not in samples
        or samples[-1] != "1"
        or "[check] player shot" in log
    ):
        raise ValueError("Expected resume without a shot")
    print(
        "Pointer navigation passed through level start, pause, cancel quit and resume"
    )


def main():
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("IStudio", "input", "Moh2"), instrument)
    log = OUT / "pointer.log"
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))
    }
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(
            FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_CARD_A=card,
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern",
            FRONTLINE_MSAA="1",
            FRONTLINE_WIDESCREEN="16:10",
            FRONTLINE_RESOLUTION="480",
            FE_SMOKE="1",
            FE_SECOND_STAGE="1",
            FE_BENCHMARK="1",
        )
        subprocess.run(
            [RUNNER, DISC, "35", "-", ""],
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=55,
        )

    validate(log.read_text(errors="replace"))


if __name__ == "__main__":
    main()
