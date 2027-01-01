import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import caption_pack as pack
from caption_bank import Cue
from captions import compile_table


class CaptionPackTests(unittest.TestCase):
    def test_only_matching_recordings_open_the_pack(self) -> None:
        ids = ["01" * 32, "02" * 32]
        entries = {key: [[0, "Check."]] for key in ids}
        raw = json.dumps({"format": pack.TAG, "entries": entries}).encode()
        sealed = pack.transform("seal", ids + ids, raw)
        self.assertEqual(pack.unpack(sealed, set(reversed(ids))), entries)
        with self.assertRaises(subprocess.CalledProcessError):
            pack.unpack(sealed, {ids[0], "03" * 32})

    def test_network_is_only_needed_to_fill_the_cache(self) -> None:
        data = b"fixture"

        def download(args: list[str | Path], **kwargs: object) -> None:
            self.assertEqual(args[-1], pack.URL)
            Path(args[args.index("--output") + 1]).write_bytes(data)

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            pack, "SHA256", hashlib.sha256(data).hexdigest()
        ), patch("subprocess.run", side_effect=download) as fetch:
            path = Path(tmp) / pack.NAME
            pack.install(path)
            pack.install(path)
            fetch.assert_called_once()
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                pack.install(path)
            path.unlink()
            data = b"truncated"
            with self.assertRaises(ValueError):
                pack.install(path)
            self.assertFalse(path.exists())

    def test_local_review_wins_and_original_english_is_unchanged(self) -> None:
        cue = Cue("6_1", "dummy", 2, False, ("",), 10, 50, 10, b"", b"abc")
        other = Cue("6_2", "dummy", 2, False, ("Stock",), 10, 50, 10, b"", b"abc")
        supplement = {cue.digest: [[0, "First."], [2, "Second."]]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            header = compile_table([cue, other], folder, pack=supplement)
            self.assertIn('"Second."', header)
            self.assertNotIn("{62,", header)
            source = folder / (cue.digest + ".json")
            source.write_text(json.dumps(dict(id=cue.digest, approved=[[0, "Custom."]])))
            header = compile_table([cue], folder, pack=supplement)
            self.assertIn('"Custom."', header)
            self.assertNotIn('"First."', header)

    def test_disc_checks_and_local_mode(self) -> None:
        with self.assertRaises(ValueError):
            pack.identities([])
        with patch.dict("os.environ", FE_CAPTIONS="local"):
            self.assertEqual(pack.load([]), {})
