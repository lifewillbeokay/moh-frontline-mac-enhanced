#!/usr/bin/env python3
"""Check the Git index, including force-added files, before publishing."""

# Adapted from lifewillbeokay/moh-rising-sun-mac-enhanced, GPL-3.0-or-later.
# Frontline accepts text only, including for the application layer.
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = re.compile(
    r"README\.md|AGENTS\.md|LICENSE|\.gitignore|docs/[\w-]+\.md|"
    r"scripts/[\w-]+\.(?:py|sh)|tests/test_[\w-]+\.(?:swift|py)|"
    r"apple/[\w-]+\.(?:swift|hpp)"
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def audit(name, mode, data):
    if mode not in ("100644", "100755") or not SOURCE.fullmatch(name):
        raise ValueError(f"Unapproved file type or path: {name}")
    if len(data) > 128 * 1024 or b"\0" in data:
        raise ValueError(f"Binary or oversized input: {name}")
    text = data.decode("utf-8")
    if "/" + "Users/" in text or text.startswith("version https://git-lfs."):
        raise ValueError(f"Personal paths or LFS pointer: {name}")


def main():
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
