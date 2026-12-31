# English subtitle preparation

The US revision 0 disc has 714 multilingual campaign cues. English is blank in
305 of them. Spanish and Italian still identify those lines. Their trigger is
the same voice start, with no timestamps inside the text. Word timings must
come from the recording. These counts exclude movies and sounds without a
multilingual record.

## Make a private review set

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
