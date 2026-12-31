"""Compile private, reviewed subtitle pages into the local game image."""
import json
import math
import textwrap

from caption_bank import OUT, catalog
from interaction import GAME

STAGES = {"6_1", "6_2"}


def pages(approved, seconds):
    if not isinstance(approved, list) or len(approved) > 24:
        raise ValueError("Expected a list of up to 24 subtitle pages")
    previous = -1
    for start, text in approved:
        if (type(start) not in (int, float) or not math.isfinite(start)
                or start <= previous or start >= seconds or (previous < 0 and start != 0)):
            raise ValueError("Page times must start at zero and increase within the recording")
        if not isinstance(text, str) or not text.strip() or not text.isprintable():
            raise ValueError("Expected printable caption text")
        text = text.translate(str.maketrans("‘’“”–—", "''\"\"--")).replace("…", "...")
        if not text.isascii() or "%" in text:
            raise ValueError("Use plain English text and spell out percentages")
        lines = textwrap.wrap(" ".join(text.split()), width=26, break_on_hyphens=False,
                              break_long_words=False)
        if len(lines) > 4 or max(map(len, lines)) > 26:
            raise ValueError("Split this page at a phrase boundary (4 lines of 26 characters)")
        yield start, lines
        previous = start


def compile_table(cues, folder):
    entries, content = {}, []
    recordings = {}
    for cue in cues:
        if cue.stage not in STAGES or cue.languages[0]:
            continue
        digest = cue.digest
        path = folder / (digest + ".json")
        if not path.is_file():
            continue
        data = json.loads(path.read_text())
        if data["id"] != digest:
            raise ValueError(f"Wrong recording in {path}")
        if digest not in recordings:
            first = len(content)
            try:
                for start, lines in pages(data["approved"], cue.seconds):
                    strings = ", ".join(json.dumps(line) for line in lines)
                    content.append(f"    {{{float(start)}f, {len(lines)}, {{{strings}}}}},")
            except (TypeError, ValueError) as error:
                raise ValueError(f"{cue.key} in {path}: {error}") from error
            recordings[digest] = first, len(content) - first
        first, count = recordings[digest]
        if count:
            stage = int(cue.stage.replace("_", ""))
            key = stage, cue.index, cue.rate, cue.samples
            value = first, count, int(cue.optional)
            if entries.setdefault(key, value) != value:
                raise ValueError(f"Ambiguous subtitle key for {cue.key}")
    lines = ["// Generated locally. Do not distribute.", "static constexpr Page pages[] = {"]
    lines.extend(content)
    lines += ["    {}", "};", "static constexpr Line lines[] = {"]
    for key, value in sorted(entries.items()):
        lines.append("    {" + ", ".join(map(str, key + value)) + "},")
    lines += ["    {}", "};", ""]
    return "\n".join(lines)


def integrate_captions(edit, files, root):
    draft = OUT / "draft"
    cues = catalog() if draft.is_dir() else ()
    files[GAME + "CaptionData.hpp"] = compile_table(cues, draft)
    files[GAME + "Captions.hpp"] = (root / "apple/Captions.hpp").read_text()
    voice = (root / "apple/CaptionVoice.hpp").read_text()
    files["FrontlineDecompiled/include/CaptionVoice.hpp"] = voice

    # Carry the identity only for the duration of the synchronous callback.
    patch = "FrontlineDecompiled/src/ea/snd/stagpat.c"
    edit(patch, '#include "ea/snd/sndi.h"', '#include "ea/snd/sndi.h"\n#include "CaptionVoice.hpp"')
    edit(patch, "            SNDBANKI_userdatacallback(&header, 1);",
         """            captions::Playing playing(patchIndex, header.rate, header.samples, result);
            SNDBANKI_userdatacallback(&header, 1);""")
    edit(GAME + "sound.cpp", '#include "game/sound.h"',
         '#include "game/sound.h"\n#include "CaptionVoice.hpp"')
    anchor = "                const char* text = strings + multi.m_offsets[language];"
    edit(GAME + "sound.cpp", anchor, anchor + """
                if (language == 0 && !text[0] && (g_Shell.field_0x218 & SHELL_SUBTITLES)
                    && !g_bInMultiplayerMode && EnhancedMissionEnabled()) {
                    captions::start(10 * g_Shell.Get_currentMission() + g_Shell.Get_currentStage());
                }""")
    popup = GAME + "pumhandler.cpp"
    edit(popup, "CUserMessageTable umTable;", '#include "Captions.hpp"\nCUserMessageTable umTable;')
    edit(popup, "    g_subtitle_queue.clear();", "    captions::clear();\n    g_subtitle_queue.clear();")
    edit(popup, "void UpdateSubtitles(float dt) {", """void UpdateSubtitles(float dt) {
    captions::update(dt);""")
    edit(popup, "    if (m_show) {\n        // Behind the top messages",
         """    bool added = m_show && captions::visible() && !g_bInMultiplayerMode &&
                 !CountShowing(m_messages[PUM_PLACE_SUBTITLE]);
    if (m_show) {
        // Behind the top messages""")
    edit(popup, "if (CountShowing(m_messages[PUM_PLACE_SUBTITLE]) > 0 &&",
         "if ((added || CountShowing(m_messages[PUM_PLACE_SUBTITLE]) > 0) &&")
    edit(popup, "    // The newest top message", """    if (added) captions::draw(m_pSubtitleFont);
    // The newest top message""")
    edit(GAME + "Moh2.cpp", "        Gameloop_Restart();",
         "        captions::clear();\n        Gameloop_Restart();")
    edit(GAME + "Moh2.cpp", "static void RestartGame();",
         '#include "CaptionVoice.hpp"\nstatic void RestartGame();')
