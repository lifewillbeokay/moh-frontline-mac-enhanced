import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from native import check_cpp

ROOT = Path(__file__).resolve().parents[1]
# Imports below use the same top-level modules as the command-line scripts.
sys.path.insert(0, str(ROOT / "scripts"))
import game_probe
from check_tree import audit
from overlay import restore_source
from smoke import validate
from sources import Sources, replace_once
from stage import stage
from verify import verify


class ProjectTests(unittest.TestCase):
    def test_overlay_reads_do_not_add_files_and_edits_compose(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch("sources.BASE", Path(tmp)):
            source = Path(tmp) / "file"
            source.write_text("original")
            files = Sources()
            self.assertEqual(files["file"], "original")
            self.assertEqual(files, {})
            files.before("file", "original", "a ")
            files.after("file", "a original", " b")
            self.assertEqual(files, {"file": "a original b"})
            self.assertEqual(source.read_text(), "original")

    def test_probe_isolates_settings_and_rejects_card_writes(self) -> None:
        inherited = {"FE_FAKE": "1", "PROBE_MAP": "bad", "FRONTLINE_CARD_A": "bad"}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, inherited):
            script, log = Path(tmp) / "game.py", Path(tmp) / "log"
            script.write_text("""from os import environ as env
from pathlib import Path
assert not {"FE_FAKE", "PROBE_MAP", "FE_OFF"}.intersection(env)
assert env["FE_SMOKE"] == "1" and env["FE_LEVEL"] == "0"
card = Path(env["FRONTLINE_CARD_A"])
assert card.parent == Path(__file__).parent
print(card)
if "FE_WRITE" in env:
    (card / "save").write_bytes(b"unexpected")
""")
            options = {"FE_LEVEL": 0, "FE_OFF": None}
            with patch.object(game_probe, "DISC", script):
                def run() -> str:
                    return game_probe.run_probe(None, log, 1, timeout=5, runner=Path(sys.executable), options=options)

                self.assertFalse(Path(run().strip()).exists())
                options["FE_WRITE"] = 1
                with self.assertRaisesRegex(ValueError, "Unexpected memory card write"):
                    run()

    def test_removing_a_probe_triggers_one_rebuild(self) -> None:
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

    def test_staging_is_stable_and_rejects_damaged_copies(self) -> None:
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

    def test_picture_and_frame_sampling(self) -> None:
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

    def test_mouse_multipliers(self) -> None:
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
        check_cpp(code)

    def test_no_binary_or_private_files(self) -> None:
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

    def test_only_packaged_frontline_icon_is_accepted(self) -> None:
        path = "apple/Frontline.icns"
        data = (ROOT / path).read_bytes()
        self.assertEqual(data[:4], b"icns")
        self.assertEqual(int.from_bytes(data[4:8], "big"), len(data))
        audit(path, "100644", data)
        for mode, payload in (("100755", data), ("100644", data[:-1])):
            with self.assertRaises(ValueError):
                audit(path, mode, payload)

    def test_disc_identity_and_executables(self) -> None:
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

    def test_source_drift_is_rejected(self) -> None:
        self.assertEqual(replace_once("a,b,c", "b", "d"), "a,d,c")
        for text in ("a,c", "b,b"):
            with self.assertRaises(ValueError):
                replace_once(text, "b", "d")

    def test_smoke_requires_real_progress_and_correct_settings(self) -> None:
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
