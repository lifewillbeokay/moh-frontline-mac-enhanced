"""Generate a local, resumable subtitle review set from the prepared US disc."""

import argparse
import json
import re
import wave
from collections import defaultdict

from caption_bank import DISC, OUT, Cue, catalog, pcm
from captions import Reading
from verify import verify

MODEL = "mlx-community/whisper-large-v3-turbo"
NAMES = ["Patterson", "Jimmy", "Jones", "John", "Castro", "Conway", "Jimbo", "Langteau",
         "Gerald", "Nijmegen", "Tarver", "Kelso", "Iverson", "Vierville"]


def hints(cue: Cue) -> list[str]:
    context = " ".join(cue.languages[1:3])
    words = [word for word in NAMES if re.search(rf"\b{word}\b", context, re.I)]
    if cue.stage == "6_1" and re.search("explosiv|morteros|alambrada", context, re.I):
        words.append("Bangalores")
    return words


def transcribe(cue: Cue, model: str) -> list[Reading]:
    import mlx_whisper
    import numpy as np
    from scipy.signal import resample_poly

    samples = pcm(cue)
    audio = np.array(samples, dtype=np.float32) / 32768
    if cue.rate != 16000:
        audio = resample_poly(audio, 16000, cue.rate)
    # Allow isolated initial consonants and final syllables some silence.
    audio = np.pad(audio, (3200, 8000))
    prompts = [None, "Military dialogue. " + ", ".join(hints(cue))]
    passes: list[Reading] = []
    # Short, single-page lines need no alignment. Reuse the acoustic
    # features for the second reading, keeping its text context independent.
    if cue.seconds <= 4:
        import mlx.core as mx
        from mlx_whisper.audio import (
            N_FRAMES,
            N_SAMPLES,
            log_mel_spectrogram,
            pad_or_trim,
        )
        from mlx_whisper.transcribe import ModelHolder

        net = ModelHolder.get_model(model, mx.float16)
        mel = log_mel_spectrogram(audio, n_mels=net.dims.n_mels, padding=N_SAMPLES)
        features = net.encoder(pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)[None])[0]
        for prompt in prompts:
            result = net.decode(features, language="en", prompt=prompt,
                                without_timestamps=True, sample_len=48)
            passes.append(dict(text=result.text.strip(), words=[]))
        return passes
    for prompt in prompts:
        result = mlx_whisper.transcribe(
            audio, path_or_hf_repo=model, language="en", temperature=0.0,
            condition_on_previous_text=False, initial_prompt=prompt,
            word_timestamps=prompt is None, verbose=None,
        )
        words = [
            (round(max(0, w["start"] - .2), 2), w["word"].strip())
            for seg in result["segments"] for w in seg.get("words", [])
        ]
        passes.append(dict(text=result["text"].strip(), words=words))
    return passes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL, help="MLX Whisper model directory or HF ID")
    parser.add_argument("--stage", action="append", help="limit to a disc stage, e.g. 6_2")
    parser.add_argument("--audio-only", action="store_true", help="write WAVs without inference")
    args = parser.parse_args()
    verify(DISC)
    groups = defaultdict(list)
    for cue in catalog():
        if not cue.languages[0]:
            groups[cue.digest].append(cue)
    if args.stage:
        known = {c.stage for takes in groups.values() for c in takes}
        if set(args.stage) - known:
            parser.error("No missing cues for that stage")
    audio = OUT / "audio"
    draft = OUT / "draft"
    for folder in (audio, draft):
        folder.mkdir(parents=True, exist_ok=True)
    for i, (key, cues) in enumerate(groups.items(), 1):
        if args.stage and not any(c.stage in args.stage for c in cues):
            continue
        cue = cues[0]
        target = draft / (key + ".json")
        if target.is_file() and not args.audio_only:
            continue
        print(f"{i}/{len(groups)} {cue.key}", flush=True)
        with wave.open(str(audio / (key + ".wav")), "wb") as stream:
            stream.setparams((1, 2, cue.rate, cue.samples, "NONE", ""))
            stream.writeframes(pcm(cue).tobytes())
        if args.audio_only:
            continue
        passes = transcribe(cue, args.model)
        row = dict(id=key, sources=[c.key for c in cues], model=args.model,
                   seconds=round(cue.seconds, 3), es=cue.languages[1], it=cue.languages[2],
                   hints=hints(cue), passes=passes, approved=[])
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(target)


if __name__ == "__main__":
    main()
