"""Keep exact build pairs with live save slots inside the single installed app."""

import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import UUID

STATES = Path.home() / "Library/Application Support/Frontline Enhanced/Campaign States"
KEY = "FEStateBuild"


def identity(path: Path) -> str:
    # Mach-O UUIDs are the same identifiers checked by the loader before restore.
    output = subprocess.check_output(["dwarfdump", "--uuid", path], text=True)
    return UUID(output.split()[1]).hex


def version(bundle: Path) -> str | None:
    with (bundle / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    value = info.get(KEY)
    if isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value):
        return value
    return "Campaign" if info.get("FEPrivateStates") else None


def retain(old: Path, app: Path, states: Path = STATES) -> None:
    content = app / "Contents"
    build = identity(content / "MacOS/Frontline Enhanced") + identity(content / "Frameworks/FrontlineGame.so")
    subprocess.run(["plutil", "-replace", KEY, "-string", build, content / "Info.plist"], check=True)
    if not old.is_dir():
        return
    readers = content / "PlugIns"
    previous = old / "Contents/PlugIns"
    for path in [*previous.glob("*.bundle"), old]:
        key = version(path)
        if not key or key == build:
            continue
        if key != "Campaign" and not any((states / key).glob("state-[0-5].fls")):
            continue
        subprocess.run(["codesign", "--verify", "--deep", "--strict", path], check=True)
        dest = readers / f"{key}.bundle"
        # Flatten the set. Each reader owns just its engine and resources.
        shutil.copytree(path, dest, ignore=shutil.ignore_patterns("PlugIns"))
        if path == old:
            subprocess.run(["plutil", "-replace", "CFBundlePackageType", "-string", "BNDL",
                            dest / "Contents/Info.plist"], check=True)
            subprocess.run(["codesign", "--force", "--sign", "-", dest], check=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", dest], check=True)


if __name__ == "__main__":
    retain(Path(sys.argv[1]), Path(sys.argv[2]))
