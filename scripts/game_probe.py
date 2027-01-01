"""Headless runs use the prepared disc and a fresh, disposable memory card."""

from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from sources import replace_once

ROOT = Path(__file__).resolve().parents[1] / ".build"
DISC = ROOT / "local/disc"
RUNNER = ROOT / "mac/apps/headless/frontline_headless"


def run_probe(module: Path | None, log: Path, seconds: int, *, timeout: int,
              inputs: str = "", frames: Path | None = None, runner: Path = RUNNER,
              prepare: Callable[[Path], str | None] | None = None,
              until: Callable[[str], bool] | None = None, options: Mapping[str, str | int | None]) -> str:
    """The card setup may return a profile slot. Omit unset options entirely."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_", "PROBE_"))}
    env.update(FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern",
               FRONTLINE_RESOLUTION="480", FRONTLINE_MSAA="1", FE_SMOKE="1")
    env.update({k: str(v) for k, v in options.items() if v is not None})
    if module:
        env["FRONTLINE_GAME_IMAGE"] = str(module)
    command: list[Path | str] = [runner, DISC, str(seconds), frames or "-", inputs]
    with tempfile.TemporaryDirectory(dir=log.parent) as folder, log.open("w") as stream:
        card = Path(folder)
        env["FRONTLINE_CARD_A"] = folder
        if prepare:
            slot = prepare(card)
            if slot is not None:
                env["FE_FIXTURE_SLOT"] = slot

        def contents() -> dict[str, bytes]:
            return {p.name: p.read_bytes() for p in card.iterdir()}

        before = contents()
        if until is None:
            subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout, check=True)
        else:
            with subprocess.Popen(command, env=env, stdout=stream, stderr=subprocess.STDOUT) as proc:
                stop_on_event(proc, log, timeout, until)
        if contents() != before:
            raise ValueError(f"Unexpected memory card write during {log.name}")
    return log.read_text(errors="replace")


def stop_on_event(proc: subprocess.Popen[bytes], log: Path, timeout: int,
                  done: Callable[[str], bool]) -> None:
    deadline = time.monotonic() + timeout
    try:
        while proc.poll() is None:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(proc.args, timeout)
            if done(log.read_text(errors="replace")):
                return
            time.sleep(.5)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, proc.args)
    finally:
        if proc.poll() is None:
            proc.kill()


def skip_intro(source: str) -> str:
    """Skip the startup movies in the instrumented test module only."""
    return replace_once(source, "if (!g_Shell.field_0x18EC) {", "if (false) {")


def build(directory: Path, names: Iterable[str], transform: Callable[[str, str], str],
          mac: Path = ROOT / "mac", *, stem: str = "review") -> Path:
    commands = subprocess.check_output(
        ["ninja", "-C", mac, "-t", "commands", "game/FrontlineGame.so"], text=True
    ).splitlines()
    link = shlex.split(commands[-1].split(" && ")[1])
    module = directory / f"{stem}.so"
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
