"""Install a pinned caption pack after disc verification, or prepare a release asset."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Literal

from caption_bank import DISC, OUT, Cue, catalog
from verify import verify

TAG = "english-captions-v1"
NAME = "GMFE69-r0-en-v1.captions"
URL = f"https://github.com/lifewillbeokay/moh-frontline-mac-enhanced/releases/download/{TAG}/{NAME}"
SHA256 = "896fe8a2c0289606e7036e7ea0c684ea5504809901ddd2b0b39a98b41edd5e5b"
CACHE = OUT / NAME
HELPER = Path(__file__).resolve().parents[1] / "apple/CaptionPack.swift"
LIMIT = 256 * 1024


def local_only() -> bool:
    return os.environ.get("FE_CAPTIONS") == "local"


def transform(mode: Literal["open", "seal"], identities: Iterable[str], data: bytes) -> bytes:
    # The same voice encoding can occur in several banks. The order on disk
    # and the order in which we walk the banks mustn't affect the key.
    key = hashlib.sha256(b"GMFE69-r0-en-v1\0")
    for identity in sorted(set(identities)):
        key.update(bytes.fromhex(identity))
    return subprocess.run(["xcrun", "swift", HELPER, mode], input=key.digest() + data,
                          stdout=subprocess.PIPE, check=True).stdout


def identities(cues: Sequence[Cue]) -> set[str]:
    gaps = [cue.digest for cue in cues if not cue.languages[0]]
    if (len(cues), len(gaps), len(set(gaps))) != (714, 305, 235):
        raise ValueError("Expected the original US revision 0 campaign voice banks")
    return set(gaps)


def unpack(data: bytes, expected: set[str]) -> dict[str, object]:
    pack = json.loads(transform("open", expected, data))
    entries: object = pack.get("entries")
    if pack.get("format") != TAG or not isinstance(entries, dict) or set(entries) != expected:
        raise ValueError("Caption pack does not match this disc")
    return entries


def export(cues: Sequence[Cue], folder: Path) -> None:
    # Allowlist only page times and final lines. No drafts, source paths,
    # foreign-language text, audio, model output or editorial notes.
    from captions import pages

    entries = {}
    expected = identities(cues)
    for cue in cues:
        if cue.languages[0] or cue.digest in entries:
            continue
        item = json.loads((folder / (cue.digest + ".json")).read_text())
        if item["id"] != cue.digest or not item["approved"]:
            raise ValueError(f"Missing review for {cue.key}")
        approved = [[start, text] for start, text in item["approved"]]
        list(pages(approved, cue.seconds))
        entries[cue.digest] = approved
    payload = json.dumps(dict(format=TAG, entries=entries), sort_keys=True).encode()
    data = transform("seal", expected, payload)
    if len(data) > LIMIT or unpack(data, expected) != entries:
        raise ValueError("Caption pack did not round-trip")
    target = OUT / "release" / NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(data)
    print(target, len(entries), "recordings, SHA-256", hashlib.sha256(data).hexdigest())


def checked(path: Path) -> bytes:
    if path.stat().st_size > LIMIT:
        raise ValueError("Oversized English caption pack")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f"English caption pack checksum mismatch at {path}")
    return data


def load(cues: Sequence[Cue]) -> dict[str, object]:
    if local_only() or not CACHE.exists():
        return {}
    return unpack(checked(CACHE), identities(cues))


def install(path: Path) -> None:
    if path.exists():
        checked(path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        partial = Path(tmp) / NAME
        subprocess.run(["/usr/bin/curl", "--fail", "--silent", "--show-error",
                        "--location", "--proto", "=https", "--max-filesize", str(LIMIT),
                        "--max-time", "45", "--retry", "2", "--output", partial, URL],
                       check=True)
        checked(partial)
        partial.replace(path)
    print("Cached the reviewed English subtitle pack.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="prepare a new private release candidate")
    args = parser.parse_args()
    verify(DISC)
    if args.export:
        export(catalog(), OUT / "draft")
    elif not local_only():
        try:
            install(CACHE)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise SystemExit(f"{error}\nCheck {URL} or build with FE_CAPTIONS=local.") from error
