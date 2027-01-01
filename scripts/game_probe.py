"""Build a private instrumented module using the current game's compile commands."""

import shlex
import subprocess
from pathlib import Path

from overlay import replace_once
from smoke import ROOT


def skip_intro(source):
    """Skip the startup movies in the instrumented test module only."""
    return replace_once(source, "if (!g_Shell.field_0x18EC) {", "if (false) {")


def build(directory, names, transform, mac=ROOT / "mac"):
    commands = subprocess.check_output(
        ["ninja", "-C", mac, "-t", "commands", "game/FrontlineGame.so"], text=True
    ).splitlines()
    link = shlex.split(commands[-1].split(" && ")[1])
    module = directory / "review.so"
    link[link.index("-o") + 1] = str(module)
    for name in names:
        unit = name if "/" in name else "game/" + name + ".cpp"
        cmd = shlex.split(next(c for c in commands if c.endswith("/src/" + unit)))
        original = Path(cmd[-1])
        probe = directory / original.name
        probe.write_text(transform(name, original.read_text()))
        obj = probe.with_suffix(".o")
        link[link.index(cmd[cmd.index("-o") + 1])] = str(obj)
        subprocess.run(
            cmd[: cmd.index("-MD")] + ["-I", original.parent, "-o", obj, "-c", probe],
            cwd=mac,
            check=True,
        )
    subprocess.run(link, cwd=mac, check=True)
    subprocess.run(["codesign", "-s", "-", "--force", module], check=True)
    return module
