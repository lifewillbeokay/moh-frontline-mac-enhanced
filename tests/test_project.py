import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
# Imports below use the same top-level modules as the command-line scripts.
sys.path.insert(0, str(ROOT / "scripts"))
from check_tree import audit
from overlay import replace_once, restore_source
from smoke import validate
from stage import stage
from verify import verify


class ProjectTests(unittest.TestCase):
    def test_removing_a_probe_triggers_one_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "pinned.cpp"
            dest = Path(directory) / "build/input.cpp"
            source.write_text("baseline")
            os.utime(source, (1, 1))
            restore_source(source, dest)
            dest.write_text("measured")
            os.utime(dest, (2, 2))
            restore_source(source, dest)
            self.assertEqual(dest.read_text(), "baseline")
            updated = dest.stat().st_mtime_ns
            self.assertGreater(updated, 2_000_000_000)
            restore_source(source, dest)
            self.assertEqual(dest.stat().st_mtime_ns, updated)

    def test_staging_is_stable_and_rejects_damaged_copies(self):
        with tempfile.TemporaryDirectory() as tmp, patch("stage.verify"):
            root = Path(tmp)
            source = root / "input"
            library = root / "support"
            source.mkdir()
            data = source / "dummy"
            data.write_bytes(b"version one")
            key = stage(source, library)
            self.assertEqual(stage(source, library), key)
            data.write_bytes(b"version two")
            self.assertEqual((library / key / "dummy").read_bytes(), b"version one")
            other = stage(source, library)
            self.assertNotEqual(key, other)
            (library / other / "dummy").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "changed"):
                stage(source, library)
            (source / "link").symlink_to(data)
            with self.assertRaisesRegex(ValueError, "symlink"):
                stage(source, library)

    def test_picture_and_frame_sampling(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "picture"
            subprocess.run(
                [
                    "swiftc",
                    "apple/Profile.swift",
                    "tests/test_profile.swift",
                    "-o",
                    exe,
                ],
                cwd=ROOT,
                check=True,
            )
            for flags in ([], ["--classic"]):
                subprocess.run([exe, *flags, "-memoryCard", directory], check=True)

    def test_mouse_multipliers(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "mouse"
            code = """
#include "apple/Look.hpp"
#include <cassert>
int main() {
    LookTuning gain;
    assert(gain.scale(true, true, false) == 1);
    gain.set(.5, 1.5);
    assert(gain.scale(false, false, false) == 1);
    assert(gain.scale(false, true, false) == 1);
    assert(gain.scale(true, false, false) == .5);
    assert(gain.scale(true, true, false) == 1.5);
    assert(gain.scale(true, true, true) == 1);
    gain.set(-5, 100);
    assert(gain.scale(true, false, false) == .25);
    assert(gain.scale(true, true, false) == 2);
    gain.set(NAN, INFINITY);
    assert(gain.scale(true, false, false) == 1);
    assert(gain.scale(true, true, false) == 1);
}
"""
            subprocess.run(
                ["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
                input=code,
                text=True,
                cwd=ROOT,
                check=True,
            )
            subprocess.run([exe], check=True)

    def test_no_binary_or_private_files(self):
        for path, mode, data in [
            (".build/disc", "100644", b"data"),
            ("apple/File.swift", "120000", b"symlink"),
            ("docs/notes.md", "100644", b"\x00"),
            ("scripts/host.py", "100644", b"/" + b"Users/test/Downloads"),
            ("README.md", "100644", b"version https://git-lfs.github.com/spec/v1"),
            ("apple/Art.icns", "100644", b"no assets"),
        ]:
            with self.assertRaises(ValueError):
                audit(path, mode, data)
        audit("apple/Main.swift", "100644", b"import Foundation")

    def test_only_packaged_frontline_icon_is_accepted(self):
        path = "apple/Frontline.icns"
        data = (ROOT / path).read_bytes()
        self.assertEqual(data[:4], b"icns")
        self.assertEqual(int.from_bytes(data[4:8], "big"), len(data))
        audit(path, "100644", data)
        for mode, payload in (("100755", data), ("100644", data[:-1])):
            with self.assertRaises(ValueError):
                audit(path, mode, payload)

    def test_disc_identity_and_executables(self):
        with tempfile.TemporaryDirectory() as directory:
            disc = Path(directory)
            (disc / "sys").mkdir()
            for code in (b"GR8E69", b"GMFE69\x00\x01", b"GMFP69\x00\x00"):
                (disc / "sys/boot.bin").write_bytes(code)
                with self.assertRaisesRegex(ValueError, "revision 0"):
                    verify(disc)
            (disc / "sys/boot.bin").write_bytes(b"GMFE69\x00\x00")
            (disc / "sys/main.dol").write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "Unexpected executable"):
                verify(disc)

    def test_source_drift_is_rejected(self):
        self.assertEqual(replace_once("a,b,c", "b", "d"), "a,d,c")
        for text in ("a,c", "b,b"):
            with self.assertRaises(ValueError):
                replace_once(text, "b", "d")

    def test_smoke_requires_real_progress_and_correct_settings(self):
        good = """[check] opened 6_1
[check] Metal samples=1
[check] classic=1 scale=3 aa=1 frame=1920x1344 visible=100 playing=1
[check] forward
[check] forward xy=0.1,-2.0 attached=0 path=0
[check] forward xy=0.3,-2.0 attached=0 path=0
[check] fire
[check] player shot
[check] classic=1 scale=3 aa=1 frame=1920x1344 visible=150 playing=1"""
        self.assertEqual(validate(good, 3, 1, True), (2, 2))
        with self.assertRaisesRegex(ValueError, "movement"):
            validate(good.replace("0.3", "0.1"), 3, 1, True)
        for key in ("attached", "path"):
            with self.assertRaisesRegex(ValueError, "movement"):
                validate(good.replace(f"{key}=0", f"{key}=1"), 3, 1, True)
        with self.assertRaisesRegex(ValueError, "movement"):
            validate(
                good.replace("xy=0.3", "\n[check] fire\n[check] forward xy=0.3"),
                3,
                1,
                True,
            )
        for word in (
            "playing=1",
            "forward",
            "fire",
            "player shot",
            "opened 6_1",
            "classic=1",
            "Metal samples=1",
            "1920x1344",
        ):
            with self.assertRaises(ValueError):
                validate(good.replace(word, "missing"), 3, 1, True)
        with self.assertRaises(ValueError):
            validate(good.replace("150", "100"), 3, 1, True)
