#!/usr/bin/env python3
"""Check the Git index, including force-added files, before publishing."""

# Adapted from lifewillbeokay/moh-rising-sun-mac-enhanced, GPL-3.0-or-later.
# The only permitted artwork is the reviewed Frontline app icon.
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_SHA256 = "814c9be424c909c0ab66305bb8141b4f15caec0cd192fd0b06ac19fbfed31b20"
SOURCE = re.compile(
    r"README\.md|AGENTS\.md|LICENSE|\.gitignore|docs/[\w-]+\.md|"
    r"pyproject\.toml|tests/native\.py|scripts/[\w-]+\.(?:py|sh)|tests/test_[\w-]+\.(?:swift|py)|"
    r"apple/[\w-]+\.(?:swift|hpp)"
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def audit(name: str, mode: str, data: bytes) -> None:
    if name == "apple/Frontline.icns":
        if mode != "100644" or hashlib.sha256(data).hexdigest() != ICON_SHA256:
            raise ValueError(f"Unapproved app icon: {name}")
        return
    if mode not in ("100644", "100755") or not SOURCE.fullmatch(name):
        raise ValueError(f"Unapproved file type or path: {name}")
    if len(data) > 128 * 1024 or b"\0" in data:
        raise ValueError(f"Binary or oversized input: {name}")
    text = data.decode("utf-8")
    if "/" + "Users/" in text or text.startswith("version https://git-lfs."):
        raise ValueError(f"Personal paths or LFS pointer: {name}")


def main() -> None:
    entries = git("ls-files", "-s", "-z").split(b"\0")
    count = 0
    for entry in filter(None, entries):
        header, path = entry.decode().split("\t", 1)
        mode, oid, stage = header.split()
        if stage != "0":
            raise ValueError(f"Unmerged entry: {path}")
        audit(path, mode, git("cat-file", "blob", oid))
        count += 1
    if not count:
        raise ValueError("Nothing tracked")
    print(f"Verified {count} project files. Review the diff for game content.")


if __name__ == "__main__":
    main()
