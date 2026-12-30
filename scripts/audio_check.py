"""Force the D-Day bunker mixer to catch up in a private, silent test build."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from game_probe import build
from mission_check import instrument as mission
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

DRIVER = "ea/snd/snddrv.c"
TRACE = r"""
    if (snddrv.mixerInited) {
        if (reads && produced == previous) ++stale;
        previous = produced;
        ++reads;
        if (reads == 2400)
            fprintf(stderr, "[mix-test] reads=%u mixes=%u stale=%u server=%u\n",
                    reads, produced, stale, serviced);
        // Block the game side. The independent 200 Hz clock keeps ticking.
        if (reads == 600) usleep(25000);
        if (reads == 1000) usleep(45000);
        if (reads == 1400) usleep(80000);
        if (reads == 1800) usleep(147000);
    }
"""


def instrument(name, source):
    if name == "Moh2":
        return mission(name, source)
    source = "#include <stdio.h>\n#include <unistd.h>\n" + source
    source = replace_once(
        source, "static s32 everyother;",
        "static s32 everyother;\nstatic unsigned reads, produced, previous, stale, serviced;",
    )
    for call, counter in (("MIXaudioslicefn(snddrv.mixOut, 160);", "produced"),
                          ("SNDSYSI_100hzserver();", "serviced")):
        source = replace_once(source, call, call + " ++" + counter + ";")
    wake = "    OSWakeupThread(&snddrv.queue);"
    return replace_once(source, wake, TRACE + wake)


def run(module, enhanced):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    with tempfile.TemporaryDirectory(dir=ROOT) as card:
        env.update(
            FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern", FRONTLINE_RESOLUTION="480",
            FRONTLINE_MSAA="1", FRONTLINE_AUDIO_LOG="1", FE_SMOKE="1",
        )
        if enhanced:
            env["FE_MISSION"] = "1"
        result = subprocess.run(
            [RUNNER, DISC, "15", "-", "6:@FORWARD+2,10:@FIRE+0.4"],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45, check=True,
        )
        if os.listdir(card):
            raise ValueError("Unexpected card write")
    log = result.stdout.decode(errors="replace")
    record = re.search(r"\[mix-test\] reads=(\d+) mixes=(\d+) stale=(\d+) server=(\d+)", log)
    if not record or "[test] level 0 6 2 difficulty" not in log:
        raise ValueError("Missing bunker or driver trace")
    reads, mixes, stale, server = map(int, record.groups())
    peak = max(float(p) for p in re.findall(r"mix peak ([\d.]+)x", log))
    clipped = sum(int(n) for n in re.findall(r"(\d+) samples clipped", log))
    gap = max(float(g) for g in re.findall(r"frame gap ([\d.]+) ms", log))
    print("Enhanced" if enhanced else "Classic", record[0], f"peak={peak}x clipped={clipped} gap={gap}ms")
    if gap < 140 or peak <= 1:
        raise ValueError("Expected a long stall and an overloaded mix")
    if enhanced:
        if stale or clipped or abs(mixes - reads) > 1 or abs(2 * server - reads) > 2:
            raise ValueError("Missed worker update, clipping or sound clock drift")
    elif not stale or not clipped:
        raise ValueError("Classic control did not reproduce the problem")


if __name__ == "__main__":
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        image = build(Path(folder), ("Moh2", DRIVER), instrument)
        run(image, False)
        run(image, True)
