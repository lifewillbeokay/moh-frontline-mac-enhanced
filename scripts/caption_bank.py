"""Read GMFE69's multilingual voice patches without modifying the prepared disc.

See Frontline Rewritten 3240378, tools/speech.py for the patch layout and
platform/src/sound/decode.cpp for the sample formats. Resolve DSP offsets as
sbadd.c + SNDPLATFORM_asyncresolvetimbre do, and size XA separately.
"""
from __future__ import annotations

import hashlib
import struct
from array import array
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".build"
DISC = ROOT / "local/disc"
OUT = ROOT / "captions"


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("Unexpected GMFE69 voice bank layout")


def u32(blob: bytes, pos: int) -> int:
    return int(struct.unpack_from(">i", blob, pos)[0])


def patch(blob: bytes, pos: int) -> dict[int, int | bytes]:
    tags: dict[int, int | bytes] = {}
    while True:
        tag = blob[pos]
        pos += 1
        if tag in (0xfe, 0xff):
            return tags
        if tag in (0xfc, 0xfd):
            continue
        size = blob[pos]
        pos += 1
        if size == 255:
            size = u32(blob, pos)
            pos += 4
        require(0 <= size <= len(blob) - pos)
        value = blob[pos:pos + size]
        tags[tag] = value if size > 4 else int.from_bytes(value, "big")
        pos += size


@dataclass(frozen=True)
class Cue:
    stage: str
    bank: str
    index: int
    optional: bool
    languages: tuple[str, ...]
    rate: int
    samples: int
    codec: int
    coefficients: bytes
    audio: bytes

    @property
    def key(self) -> str:
        return f"{self.stage}:{self.bank}:{self.index}"

    @property
    def digest(self) -> str:
        h = hashlib.sha256(struct.pack(">III", self.codec, self.rate, self.samples))
        h.update(self.coefficients)
        h.update(self.audio)
        return h.hexdigest()

    @property
    def seconds(self) -> float:
        return self.samples / self.rate


def read_bank(path: Path) -> Iterator[Cue]:
    blob = path.read_bytes()
    if b"SMUL" not in blob:
        return
    bank = u32(blob, 28)
    require(bank > 0 and blob[bank:bank + 4] == b"BNKb")
    count = struct.unpack_from(">H", blob, bank + 6)[0]
    first = None
    found = 0
    for i in range(count):
        slot = bank + 20 + 4 * i
        offset = u32(blob, slot)
        if not offset:
            continue
        tags = patch(blob, slot + offset + 4)
        numbers = {k: v for k, v in tags.items() if isinstance(v, int)}
        dsp = numbers.get(0x8c, 0x200) & 0x200
        if dsp and first is None:
            first = numbers[0x88]
        data = tags.get(0x14, b"")
        if not isinstance(data, bytes) or b"SMUL" not in data:
            continue
        meta = data[data.index(b"SMUL"):]
        size, n, optional, color, *starts = struct.unpack_from("<9I", meta, 4)
        require(40 <= size <= len(meta) and n == 5 and optional < 2 and color < 3)
        strings = []
        for start in starts:
            end = meta.index(b"\0", 40 + start, size)
            strings.append(meta[40 + start:end].decode("latin1").strip())
        rate, samples, codec = numbers[0x84], numbers[0x85], numbers[0xa0]
        require(samples > 0 and rate > 0 and tags.get(0x82, 1) == 1)
        start = bank + numbers[0x88]
        coeff = tags.get(0x8f, b"")
        if not isinstance(coeff, bytes):
            raise ValueError("Invalid voice coefficients")
        if dsp and first is not None:
            require(codec == 18 and len(coeff) == 33)
            start += u32(blob, bank + 8) - first
            length = (samples + 13) // 14 * 8
        else:
            require(codec == 10)
            length = (samples + 27) // 28 * 15
        require(bank <= start and start + length <= len(blob))
        found += 1
        yield Cue(path.parent.name, path.stem, i, bool(optional), tuple(strings),
                  rate, samples, codec, coeff, blob[start:start + length])
    require(found == blob.count(b"SMUL"))


def catalog() -> list[Cue]:
    paths = sorted((DISC / "files/DATA").glob("[1-6]/*/*.abk"))
    paths.sort(key=lambda p: {"6_2": 0, "6_1": 1}.get(p.parent.name, 2))
    return [cue for path in paths for cue in read_bank(path)]


def pcm(cue: Cue) -> array[int]:
    """Mono signed 16-bit samples, including the partial final block."""
    dsp = cue.codec == 18
    require(dsp or cue.codec == 10)
    if dsp:
        coeff = struct.unpack_from(">16h", cue.coefficients)
    else:
        coeff = (0, 0, 240, 0, 460, -208, 392, -220)
    h1: float = 0
    h2: float = 0
    out = array("h")
    width = 8 if dsp else 15
    for i in range(0, len(cue.audio), width):
        header = cue.audio[i]
        pred, shift = header >> 4, header & 15
        require(2 * pred < len(coeff) and shift <= 12)
        a, b = coeff[2 * pred:2 * pred + 2]
        scale = 1 << (shift if dsp else 12 - shift)
        for byte in cue.audio[i + 1:i + width]:
            for n in (byte >> 4, byte & 15):
                delta = (n - 16 if n >= 8 else n) * scale
                if dsp:
                    y = delta + ((1024 + a * h1 + b * h2) >> 11)
                    y = min(32767, max(-32768, y))
                else:
                    y = delta + (a * h1 + b * h2) / 256
                h2, h1 = h1, y
                out.append(min(32767, max(-32768, round(y))))
    require(len(out) >= cue.samples)
    return out[:cue.samples]
