import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from state_readers import KEY, retain, version


class StateReaderTests(unittest.TestCase):
    def test_one_flat_reader_per_live_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "previous.app"
            new = root / "new.app"
            states = root / "slots"
            plugins = old / "Contents/PlugIns"
            previous, empty, same = ("a"*64, "b"*64, "c"*64)
            bundles: list[tuple[Path, dict[str, str | bool]]] = [
                (new, {}),
                (old, {KEY: previous}),
                (plugins / "Campaign.bundle", {"FEPrivateStates": True}),
                (plugins / "unused.bundle", {KEY: empty}),
                (plugins / "current.bundle", {KEY: same}),
            ]
            for path, info in bundles:
                (path / "Contents").mkdir(parents=True)
                (path / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
            for key in (previous, same):
                (states / key).mkdir(parents=True)
                (states / key / "state-5.fls").touch()
            with patch("state_readers.identity", return_value="c"*32), patch("state_readers.subprocess.run"):
                retain(old, new, states)
            copied = new / "Contents/PlugIns"
            self.assertEqual({version(b) for b in copied.iterdir()}, {"Campaign", previous})
            self.assertFalse((copied / f"{previous}.bundle/Contents/PlugIns").exists())
            self.assertTrue((states / previous / "state-5.fls").is_file())
