"""Check the four executable inputs at every build, including cached builds."""

import hashlib
from pathlib import Path

# Source: Kyle Kroeger's config/GMFE69/target.json at cd1cde66.
BOOT = "10aa1b5389f2f02f22d3fec71a0bf3f657d25aff35b87ca180c3a1b1c9cc0128"
EXPECTED = {
    "sys/main.dol": BOOT,
    "files/Moh2BootRel.dol": BOOT,
    "files/Moh2RelGC.elf": "8a3e0c1db8be94a7c1a320ca7586f59dd723d7f8768c2c711565af894fda589c",
    "files/Moh2StubRelGC.elf": "8e9d0c35c2e935673b2ead2c7849d232ef48fbdf204ee3234782a998a34b1fbf",
}


def verify(disc: Path) -> None:
    with (disc / "sys/boot.bin").open("rb") as stream:
        if stream.read(8) != b"GMFE69\x00\x00":
            raise ValueError("Expected Frontline for GameCube, USA revision 0")
    for name, expected in EXPECTED.items():
        if hashlib.sha256((disc / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected executable in {name}")
    if not (disc / "files/DATA/6/6_1/level.viv").is_file():
        raise ValueError("Missing the opening level archive")


if __name__ == "__main__":
    try:
        verify(Path(__file__).resolve().parents[1] / ".build/local/disc")
    except (OSError, ValueError) as error:
        raise SystemExit(f"Check the prepared disc. {error}") from error
    print("GMFE69 USA rev 0 · all four executable digests match")
