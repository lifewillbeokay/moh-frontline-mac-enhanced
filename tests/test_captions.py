import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from caption_bank import Cue
from captions import compile_table, pages


def recording():
    return Cue("6_2", "synthetic", 9, False, ("",) * 5, 16000, 64000, 10, b"", b"x")


def approve(directory, cue, text):
    path = directory / (cue.digest + ".json")
    path.write_text(json.dumps(dict(id=cue.digest, approved=text)))


class Captions(unittest.TestCase):
    def test_wrap_and_time_bounds(self):
        text = "A few short test words to spread across two lines."
        lines = list(pages([[0, text], [2, "More words."]], 3))
        self.assertEqual(len(lines[0][1]), 2)
        self.assertEqual(" ".join(lines[0][1]), text)
        for bad in ([[1, "First"]], [[0, "0"], [0, "1"]], [[0, "0"], [3, "1"]],
                    [[0, "x" * 27]], [[0, "wrap " * 22]], [[0, "a\nb"]], [[0, ""]]):
            with self.assertRaises(ValueError):
                list(pages(bad, 3))

    def test_only_reviewed_gaps_and_unambiguous_keys(self):
        cue = recording()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            empty = compile_table([], path)
            self.assertEqual(compile_table([cue], path), empty)
            approve(path, cue, [])
            self.assertEqual(compile_table([cue], path), empty)
            approve(path, cue, [[0, "Test."]])
            stock = replace(cue, languages=("Existing",))
            self.assertEqual(compile_table([stock], path), empty)
            duplicate = replace(cue, index=7)
            table = compile_table([cue, duplicate], path)
            self.assertEqual(table.count('"Test."'), 1)
            self.assertIn("{62, 7, 16000, 64000,", table)
            other = replace(cue, audio=b"y")
            approve(path, other, [[0, "Different."]])
            with self.assertRaises(ValueError):
                compile_table([cue, other], path)

    def test_native_caption_lifetime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "game").mkdir()
            (root / "game/sound.h").write_text("struct CSoundSysLock {};")
            cue = recording()
            optional = replace(cue, index=8, optional=True)
            approve(root, cue, [[0, "First"], [2, "Second"]])
            (root / "CaptionData.hpp").write_text(compile_table([cue, optional], root))
            src = root / "test.cpp"
            src.write_text(r"""
#include <cassert>
#include <cstring>
struct { int field_0x218 = 1; } g_Shell;
constexpr int SHELL_SUBTITLES = 1;
struct { float m_heightScale = 1; } g_screen;
struct { bool paused = false; bool bIsGamePaused() {return paused;} } g_Pause;
struct CColor { CColor(int, int, int, int) {} };
struct CFont {
    const char* last = nullptr;
    void SetColor(CColor) {}
    void DrawTextCentered(float y, const char* row) { assert(y == 402); last = row; }
};
static bool stopped;
extern "C" int SNDover(int handle) { assert(handle == 11); return stopped; }
#include "Captions.hpp"
int main() {
    using namespace captions;
    CFont font;
    {
        Playing voice(9,16000,64000,11);
        start(61); assert(!visible());
        start(62); assert(visible());
        { Playing shout(8,16000,64000,12); start(62); }
        assert(current.handle == 11 && playing.handle == 11);
    }
    assert(!current.handle);
    update(60); draw(&font); assert(!strcmp(font.last,"First"));
    g_Pause.paused = true; update(180); assert(playing.page == 0);
    auto saved = playing;
    g_Pause.paused = false; update(60); draw(&font); assert(!strcmp(font.last,"Second"));
    update(140); assert(!visible());
    playing = saved; assert(playing.page == 0);
    stopped = true; update(1); assert(!visible());
    playing = saved; g_Shell.field_0x218 = 0; update(1); assert(!playing.line);
}
""")
            subprocess.run(["c++", "-std=c++17", "-I", ROOT / "apple", "-I", root,
                            src, "-o", root / "test"], check=True)
            subprocess.run([root / "test"], check=True)
