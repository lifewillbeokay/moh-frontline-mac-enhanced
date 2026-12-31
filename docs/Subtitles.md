# English subtitles

Build the game as usual and turn on **Settings → Subtitles** in Enhanced
before the next voice line. The standard build automatically installs the
[English subtitle pack](https://github.com/lifewillbeokay/moh-frontline-mac-enhanced/releases/tag/english-captions-v1).
Existing installations can update with `git pull --ff-only` and
`./scripts/build.sh`. You do not need Whisper, a Python environment for
speech recognition or any manual review.

## How the pack works

After the US revision 0 disc check the build downloads the pinned pack
once from GitHub and verifies its SHA-256. Apple CryptoKit opens it locally
using the fingerprints of the 235 distinct voice recordings on your disc.
The pack contains the recording identifiers, reviewed text and 277 page
starts. It contains no audio, third-party translations or draft material.
The download URL is fixed. No disc contents or fingerprints are uploaded.

The cache at `.build/captions/GMFE69-r0-en-v1.captions` supports offline
rebuilds. For an offline installation, copy that file from the release to
the same location before building. If it fails the checksum, move the
damaged file aside and rebuild to fetch a fresh copy. To build using only
your own local reviews and the original disc text, run
`FE_CAPTIONS=local ./scripts/build.sh`. This also skips the pack download.

The reviewed supplement is unofficial and separate from the source code
license. This project is not endorsed by or affiliated with EA or its licensors.

## Coverage

The US revision 0 disc has 714 multilingual campaign cues. English is blank in
305 of them. Spanish and Italian still identify those lines. Their trigger is
the same voice start, with no timestamps inside the text. Word timings must
come from the recording. These counts exclude movies and sounds without a
multilingual record.

## Optional local transcription and corrections

Prepare the game as in the [build guide](../README.md). From the project root
on Apple silicon, the optional tools below operate under the ignored
`.build/captions` folder. Never publish this folder or attach it to issues.

```sh
python3 scripts/transcribe.py --audio-only --stage 6_2
uv venv --python 3.12 .build/caption-env
uv pip install --python .build/caption-env/bin/python mlx-whisper==0.4.3
.build/caption-env/bin/python scripts/transcribe.py --stage 6_2
```

Omit the stage argument to prepare all 19 stages. The first run may download
the MLX Whisper large-v3 Turbo model. Use `--model /path/to/local/model`
for an existing MLX model. Audio stays local. Inference runs during
preparation only. Run again to resume without changing completed drafts.
To regenerate a line, move its JSON file aside first.

- `audio/<id>.wav` is the individual voice from the bank. The ID covers the
  exact encoded sample, coefficients, rate, codec and length. The 305 blank
  entries yield 235 recordings, around 8 minutes 20 seconds of audio.
- `draft/<id>.json` links every source patch to both translations and two
  English readings. The first has no prompt. The second uses a short context
  prompt with possible names and places. For clips over four seconds the
  first pass also supplies approximate word starts, in seconds.
- Listen to each take. Check names, negations, numbers, accents and ranks
  against the briefing, nearby speech and both translations. A name can be
  the addressee. Keep the spoken wording. Leave uncertain lines unapproved.
  Matching translations alone would group these into only 186 pairs and
  conceal distinct takes.

The bank reader follows [Edgar Zarco's speech catalog](https://github.com/chocoguy/FrontlineRewritten/blob/3240378ee16ae5d4131519830c796a653b28e401/tools/speech.py)
and [sample decoders](https://github.com/chocoguy/FrontlineRewritten/blob/3240378ee16ae5d4131519830c796a653b28e401/platform/src/sound/decode.cpp).
It also handles the separate voice banks, first-patch DSP addressing and
15-byte EA-XA blocks.

## Try a local draft

Run the transcription command without the stage argument for the campaign.
To try a first pass before review, run
`python3 scripts/captions.py --preview`, then
`FE_CAPTIONS=local ./scripts/build.sh`.
This uses local drafts where reviewed text is missing and skips pages it
cannot fit. Drafts can mishear names, short commands and numbers. To go back,
run `python3 scripts/captions.py --reviewed-only` and rebuild. A reviewed
entry always takes priority. This choice stays in the ignored draft folder.

## Override individual lines

Edit the `approved` list in each private draft you have verified. Each pair
contains a start in seconds from the start of the voice and the spoken words
for that page. For example, a synthetic two-page entry looks like this.

```json
"approved": [[0, "Test message."], [2.5, "Second part."]]
```

Use increasing times within the recording. Each page must fit four rows of
26 characters in the original font. The build rejects invalid pages. Leave
the list empty to use the pack entry. A local approval takes priority over
the pack, which takes priority over any unreviewed preview. Rebuild with `./scripts/build.sh` and
enable **Subtitles** in the Enhanced pause menu. Nothing is downloaded or
transcribed while playing. The generated header and the app are private.

The new English pages follow the toggle, including orders whose translations
are always visible in other languages. Existing nonempty captions, their
display rules and Classic gameplay stay on the original path. A new order
takes priority over incidental shouts. An original subtitle has priority
over the supplement. The page clock stops during pause and goes back with a
quick load. Leaving a voice early cancels its remaining pages.

For a reviewed bunker opening, run the following after building.

```sh
python3 scripts/caption_check.py 6_2 6_1
python3 scripts/caption_check.py --timing
```

The first compares fixed-step player, weapon, soldier-count and objective
samples with the toggle off and on. The second measures real-time 3× Metal
presentation with a separate test module, an offscreen 60 Hz display and a
temporary memory card. Both check the captain's opening voice in 6_2.


## Coverage checks

Run `python3 scripts/captions.py` for counts by stage. Add `--check` to
require all 305 blank English records to have reviewed text. Run
`python3 -m unittest discover -s tests -p test_captions.py -v` to exercise
each available source against a mock voice and font. This checks time,
layout bounds, interruptions and expiry independently of the mission scripts.

The nine stages with gaps are 6_1, 6_2, 1_1, 2_1, 2_2, 2_3, 3_1, 3_3 and
5_1. Multiple banks can contain the same recording. At build time each
source binds to its exact audio digest. At playback the selected patch number,
rate, sample count and stage identify the local page sequence. The build
rejects conflicting identities. The other 409 English records use the
original text. Counts refer to stored cues. Some may never fire in play.

## Local validation on Apple M1

The local review covered all 235 distinct recordings. The full table mapped
305 sources to 291 distinct playback keys. Synthetic voice and font checks
exercised every source through every timed page and expiry. The source tree contains neither
campaign audio nor the reviewed text. The separate release supplies the captions.

A private comparison against the game code at `4ac24e0` used a fixed
random seed, single-step updates, scripted movement, look and fire,
subtitles enabled, and a fresh temporary card for each run. The nine affected
stage openings matched on all 5,369 common samples of position, health,
weapon, ammo, soldier counts and objective status. These measurements cover
the opening of each stage. They cannot establish that every voice is reachable
or that every line is audible on a full playthrough.

The final timing runs used the build including spatial audio support with
its default setting, Metal at 3×, 16:10, MSAA off, and a 60 Hz offscreen
display. The route walks toward the captain, fires and walks again. Each
11–33 second window had 1,318 game ticks and 1,318 retraces. Timing varied
on a shared machine.

| Order | Subtitles | Distinct FPS during speech (14–23 s) | Distinct FPS (11–33 s) | p99 gap (ms) | Max gap (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| First | Off | 60.00 | 59.86 | 16.79 | 35.31 |
| Second | On | 59.89 | 59.68 | 16.85 | 82.71 |
| Third | On | 59.89 | 59.55 | 17.39 | 92.78 |
| Fourth | Off | 59.89 | 59.68 | 16.87 | 48.34 |

The two enabled runs each repeated one frame during the speech window.
All gaps over 50 ms fell outside the speech. Their cause remains unconfirmed.

In a separate 4:3 bunker test, a quick save at update 365 was loaded at
update 620. The next 220 gameplay samples, page numbers and elapsed caption
times matched, including the change to the final phrase. A separate 16:10
capture showed all three pages inside the HUD. The original Spanish and
Italian text was used for context and spellings. The spoken audio took
priority where translations disagreed. Some wording in a heavily accented
loudspeaker announcement in 5_1 remains uncertain.
