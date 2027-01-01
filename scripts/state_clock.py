"""Build an isolated headless runner with audio interrupts tied to test updates."""

import shlex
import shutil
import subprocess
from pathlib import Path

from game_probe import ROOT
from sources import replace_once

# Process 200 AX buffers per second at the game's NTSC tick cadence. Drop
# host timer interrupts during the replay. Keep driver retries intact.
CLOCK = """
static char simulated;
void AxFrame(void*);
extern "C" void TestAudioStep(int tick) {
    for (int i = (tick - 1) * 1001 / 300; i < tick * 1001 / 300; ++i) {
        frontline::os::RaiseInterrupt(AxFrame, &simulated);
        frontline::os::SafePoint();
    }
}
void AxFrame(void* retry) {
    if (retry == &simulated) retry = nullptr;
    else if (!retry) return;
"""


def runner(out: Path) -> Path:
    mac = ROOT / "mac"
    commands = subprocess.check_output(
        ["ninja", "-C", mac, "-t", "commands", "frontline_headless"], text=True
    ).splitlines()
    cmd = shlex.split(next(c for c in commands if c.endswith("/platform/src/audio.cpp")))
    source = Path(cmd[-1])
    test = out / "audio.cpp"
    test.write_text(replace_once(source.read_text(), "void AxFrame(void* retry) {", CLOCK))
    obj = out / "audio.cpp.o"
    subprocess.run(cmd[:cmd.index("-MD")] + ["-I", source.parent, "-o", obj, "-c", test],
                   cwd=mac, check=True)
    link = shlex.split(commands[-1].split(" && ")[1])
    archive = "platform/libfrontline_platform.a"
    copy = out / "clock.a"
    shutil.copyfile(mac / archive, copy)
    subprocess.run(["ar", "r", copy, obj], check=True)
    path = out / "clock"
    link[link.index(archive)] = str(copy)
    link[link.index("-o") + 1] = str(path)
    subprocess.run(link, cwd=mac, check=True)
    return path
