import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from caption_bank import Cue, patch, pcm, read_bank
from transcribe import hints


def sample(codec: int, data: bytes, n: int) -> Cue:
    return Cue("1_1", "test", 3, False, ("", "Patterson!", "Johnstown"), 16000,
               n, codec, bytes(33) if codec == 18 else b"", data)


class CaptionBankTests(unittest.TestCase):
    def test_isolated_dsp_nibbles_and_final_block(self) -> None:
        voice = sample(18, bytes([2, 0x18, 0x7f]) + bytes(5), 3)
        self.assertEqual(list(pcm(voice)), [4, -32, 28])
        self.assertEqual(hints(voice), ["Patterson"])

    def test_xa_predictor_and_block_stride(self) -> None:
        data = bytes([12]) + bytes([0x11] * 14) + bytes([0x1c, 0x1e]) + bytes(13)
        self.assertEqual(list(pcm(sample(10, data, 30))), [1] * 28 + [2, 0])
        with self.assertRaises(ValueError):
            pcm(sample(10, data[:15], 30))

    def test_rate_and_sample_count_are_part_of_identity(self) -> None:
        data = bytes(15)
        self.assertNotEqual(sample(10, data, 2).digest, sample(10, data, 3).digest)

    def test_extended_tag_and_bad_length(self) -> None:
        self.assertEqual(patch(b"\xfc\x14\xff\0\0\0\5abcde\xff", 0), {20: b"abcde"})
        with self.assertRaises(ValueError):
            patch(b"\x14\x7fshort", 0)

    def test_bank_without_caption_data_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "silent.abk"
            path.write_bytes(b"empty")
            self.assertEqual(list(read_bank(path)), [])

    def test_dsp_bank_first_sample_offset_is_rebased(self) -> None:
        meta = struct.pack("<4s9I", b"SMUL", 46, 5, 1, 0, 0, 1, 3, 5, 5) + b"\0a\0b\0\0"
        tags = (bytes([20, len(meta)]) + meta + bytes.fromhex("84023e80 85010e a00112 "
                "88020400 8f21") + bytes(33) + b"\xff")
        bank = bytearray(32 + 160 + 8)
        struct.pack_into(">i", bank, 28, 32)
        struct.pack_into(">4s2xHii4xi", bank, 32, b"BNKb", 1, 160, 8, 4)
        bank[60:60+len(tags)] = tags
        bank[-8:] = b"\0" + b"\x21" * 7
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "voice.abk"
            path.write_bytes(bank)
            cue, = read_bank(path)
            self.assertEqual(cue.languages, ("", "a", "b", "", ""))
            self.assertTrue(cue.optional)
            self.assertEqual(list(pcm(cue)), [2, 1] * 7)
            path.write_bytes(bank[:-1])
            with self.assertRaises(ValueError):
                list(read_bank(path))
