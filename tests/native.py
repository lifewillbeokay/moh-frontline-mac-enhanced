"""Compile and run a synthetic C++ test without linking the game."""

import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_cpp(source: str, *flags: str | Path, standard: str = "c++17", timeout: int | None = None) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "check"
        subprocess.run(
            ["c++", f"-std={standard}", "-Wall", "-Wextra", "-Werror", *flags,
             "-Iapple", "-x", "c++", "-", "-o", binary],
            input=source, cwd=ROOT, text=True, check=True,
        )
        subprocess.run([binary], cwd=tmp, timeout=timeout, check=True)
