"""Install a read-only input for both profiles outside the source directory."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from verify import verify


def identity(root: Path) -> str:
    # A changed file gets a different directory. Never replace another build's disc.
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("An extracted disc must not contain symlinks")
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            part = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    part.update(chunk)
            digest.update(part.digest())
    return "GMFE69-r0-" + digest.hexdigest()[:20]


def stage(disc: Path, library: Path) -> str:
    verify(disc)
    key = identity(disc)
    dest = library / key
    library.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dest.is_symlink():
        raise ValueError("Unexpected symlink at the installed disc path")
    if dest.exists():
        if identity(dest) != key:
            raise ValueError("Installed disc has changed. Move it aside and rebuild.")
    else:
        with tempfile.TemporaryDirectory(dir=library) as tmp:
            copy = Path(tmp) / "disc"
            # APFS clone copies on write. A different source volume may need a full copy.
            if subprocess.run(
                ["cp", "-cR", disc, copy], check=False, capture_output=True
            ).returncode:
                shutil.copytree(disc, copy, dirs_exist_ok=True)
            if identity(copy) != key:
                raise ValueError("Incomplete disc copy")
            os.rename(copy, dest)
    verify(dest)
    return key


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    print(
        stage(
            root / ".build/local/disc",
            Path.home() / "Library/Application Support/Frontline Mac/Discs",
        )
    )
