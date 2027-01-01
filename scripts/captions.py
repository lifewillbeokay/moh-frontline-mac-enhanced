"""Compile reviewed subtitle pages into the local game image."""

from __future__ import annotations

import argparse
import json
import math
import textwrap
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Literal, TypedDict

import caption_pack
from caption_bank import DISC, OUT, Cue, catalog
from sources import GAME, Sources
from verify import verify

Page = tuple[float, list[str]]
Status = Literal["reviewed", "draft", "missing"]


class Reading(TypedDict):
    text: str
    words: list[tuple[float, str]]


def pages(approved: object, seconds: float) -> Iterator[Page]:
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


def preview_pages(reading: Reading, seconds: float) -> list[Page]:
    """Optional unverified first pass. Split on speech beats, never mid-word."""
    try:
        return list(pages([[0, reading["text"]]], seconds))
    except ValueError:
        pass
    result, start = [], 0.0
    words: list[str] = []
    for time, word in reading["words"]:
        if not word:
            continue
        phrase = " ".join(words)
        boundary = len(phrase) >= 35 and phrase.endswith((".", "!", "?", ","))
        if words and (boundary or len(phrase) + len(word) > 72):
            result.append([start, phrase])
            words, start = [], time
        words.append(word)
    if words:
        result.append([start, " ".join(words)])
    try:
        return list(pages(result, seconds))
    except ValueError:
        return []


def prepare(cue: Cue, folder: Path, pack: Mapping[str, object] | None = None) -> tuple[Status, list[Page]]:
    digest = cue.digest
    path = folder / (digest + ".json")
    data = None
    if path.is_file():
        data = json.loads(path.read_text())
        if data["id"] != digest:
            raise ValueError(f"Wrong recording in {path}")
    try:
        if data and data["approved"]:
            return "reviewed", list(pages(data["approved"], cue.seconds))
        if pack and digest in pack:
            return "reviewed", list(pages(pack[digest], cue.seconds))
        if data and (folder / ".preview").is_file():
            preview = preview_pages(data["passes"][0], cue.seconds)
            if preview:
                return "draft", preview
        return "missing", []
    except (TypeError, ValueError) as error:
        raise ValueError(f"{cue.key} in {path}: {error}") from error


def compile_table(cues: Iterable[Cue], folder: Path, audit: dict[str, Status] | None = None,
                  *, pack: Mapping[str, object] | None = None) -> str:
    entries: dict[tuple[int, int, int, int], tuple[int, int, int]] = {}
    identities: dict[tuple[int, int, int, int], str] = {}
    recordings: dict[str, tuple[int, int, Status]] = {}
    content: list[str] = []
    for cue in cues:
        if cue.languages[0]:
            continue
        digest = cue.digest
        stage = int(cue.stage.replace("_", ""))
        key = stage, cue.index, cue.rate, cue.samples
        if identities.setdefault(key, digest) != digest:
            raise ValueError(f"Ambiguous subtitle key for {cue.key}")
        if digest not in recordings:
            status, wrapped = prepare(cue, folder, pack)
            first = len(content)
            for start, lines in wrapped:
                strings = ", ".join(json.dumps(line) for line in lines)
                content.append(f"    {{{float(start)}f, {len(lines)}, {{{strings}}}}},")
            recordings[digest] = first, len(wrapped), status
        first, count, status = recordings[digest]
        if audit is not None:
            audit[cue.key] = status
        if count:
            value = first, count, int(cue.optional)
            if entries.setdefault(key, value) != value:
                raise ValueError(f"Inconsistent display priority for {cue.key}")
    lines = ["// Generated locally. Do not distribute.", "static constexpr Page pages[] = {"]
    lines.extend(content)
    lines += ["    {}", "};", "static constexpr Line lines[] = {"]
    for key, value in sorted(entries.items()):
        lines.append("    {" + ", ".join(map(str, key + value)) + "},")
    lines += ["    {}", "};", ""]
    return "\n".join(lines)


def integrate_captions(files: Sources) -> None:
    draft = OUT / "draft"
    cues = catalog() if draft.is_dir() or caption_pack.CACHE.exists() else ()
    pack = caption_pack.load(cues)
    files[GAME + "CaptionData.hpp"] = compile_table(cues, draft, pack=pack)
    if pack:
        print(f"English captions ready for {len(pack)} distinct recordings.")
    files.install(GAME, "Captions.hpp")
    files.install("FrontlineDecompiled/include/", "CaptionVoice.hpp")

    # Carry the identity only for the duration of the synchronous callback.
    patch = "FrontlineDecompiled/src/ea/snd/stagpat.c"
    files.after(patch, '#include "ea/snd/sndi.h"', '\n#include "CaptionVoice.hpp"')
    files.before(patch, "            SNDBANKI_userdatacallback(&header, 1);",
                  '            captions::Playing playing(patchIndex, header.rate, header.samples, result);\n')
    files.after(GAME + "sound.cpp", '#include "game/sound.h"', '\n#include "CaptionVoice.hpp"')
    files.after(GAME + "sound.cpp", "                const char* text = strings + multi.m_offsets[language];",
                 """
                if (language == 0 && !text[0] && (g_Shell.field_0x218 & SHELL_SUBTITLES)
                    && !g_bInMultiplayerMode && EnhancedMissionEnabled()) {
                    captions::start(10 * g_Shell.Get_currentMission() + g_Shell.Get_currentStage());
                }""")
    popup = GAME + "pumhandler.cpp"
    files.before(popup, "CUserMessageTable umTable;", '#include "Captions.hpp"\n')
    files.before(popup, "    g_subtitle_queue.clear();", '    captions::clear();\n')
    files.after(popup, "void UpdateSubtitles(float dt) {", '\n    captions::update(dt);')
    files.edit(popup, "    if (m_show) {\n        // Behind the top messages",
                """    bool added = m_show && captions::visible() && !g_bInMultiplayerMode &&
                 !CountShowing(m_messages[PUM_PLACE_SUBTITLE]);
    if (m_show) {
        // Behind the top messages""")
    files.edit(popup, "if (CountShowing(m_messages[PUM_PLACE_SUBTITLE]) > 0 &&",
                "if ((added || CountShowing(m_messages[PUM_PLACE_SUBTITLE]) > 0) &&")
    files.before(popup, "    // The newest top message", '    if (added) captions::draw(m_pSubtitleFont);\n')
    files.before(GAME + "Moh2.cpp", "        Gameloop_Restart();", '        captions::clear();\n')
    files.before(GAME + "Moh2.cpp", "static void RestartGame();", '#include "CaptionVoice.hpp"\n')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--preview", action="store_true", help="include unverified draft text on rebuild")
    modes.add_argument("--reviewed-only", action="store_true", help="restore reviewed-only builds")
    parser.add_argument("--check", action="store_true", help="require every gap to be reviewed")
    args = parser.parse_args()
    verify(DISC)
    cues = catalog()
    missing = [c for c in cues if not c.languages[0]]
    folder = OUT / "draft"
    marker = folder / ".preview"
    if args.preview:
        if not folder.is_dir():
            parser.error("Run scripts/transcribe.py first")
        marker.touch()
    elif args.reviewed_only:
        marker.unlink(missing_ok=True)
    audit: dict[str, Status] = {}
    compile_table(cues, folder, audit, pack=caption_pack.load(cues))
    if marker.exists():
        print("Preview enabled. Unreviewed text may be incorrect.")
    for stage in sorted({c.stage for c in missing}):
        states = [audit[c.key] for c in missing if c.stage == stage]
        print(stage, len(states), "gaps,", states.count("reviewed"), "reviewed,",
              states.count("draft"), "draft,", states.count("missing"), "omitted")
    print(len(cues), "records,", len(missing), "gaps,",
          len({c.digest for c in missing}), "distinct recordings")
    if args.check and (len(cues) != 714 or len(missing) != 305
                       or list(audit.values()).count("reviewed") != 305):
        raise SystemExit("Expected 305 reviewed English gaps in 714 US campaign records")


if __name__ == "__main__":
    main()
