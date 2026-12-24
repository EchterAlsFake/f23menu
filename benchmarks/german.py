"""Small German speech smoke test using the first twelve test WAVs in Google FLEURS de_de."""

import argparse
import re
import time
from pathlib import Path
from statistics import median


def words(text):
    return re.findall(r"\w+", text.casefold())


def word_edits(ref, hyp):
    """Levenshtein distance over case-folded word lists."""
    row = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, start=1):
        prev, row = row, [i]
        for j, b in enumerate(hyp, start=1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
    return row[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("data", type=Path, help="Folder with test.tsv and test/*.wav")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    import numpy as np
    import openvino_genai as genai
    from scipy.io import wavfile

    refs = {}
    for line in (args.data / "test.tsv").read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if not re.fullmatch(r"[0-9]+\.wav", fields[1]):
            parser.error("unexpected filename in the German test manifest")
        refs[fields[1]] = words(fields[2])
    clips = [args.data / "test" / name for name in sorted(refs)[:12]]
    if len(clips) != 12 or not all(p.is_file() for p in clips):
        parser.error("expected the first 12 German test WAVs in filename order")
    settings = {}
    if args.cache:
        args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        settings["CACHE_DIR"] = str(args.cache.resolve())
    pipe = genai.WhisperPipeline(str(args.model.resolve()), "NPU", **settings)
    print(args.model.name)
    n = errors = duration = 0
    runtimes = []
    for p in clips:
        sr, a = wavfile.read(p)
        if sr != 16000 or a.ndim != 1 or a.dtype != np.float32:
            raise ValueError("use the original FLEURS WAV files")
        seconds = len(a) / sr
        audio = a.tolist()
        if not runtimes:
            pipe.generate(
                audio, language="<|de|>", task="transcribe", return_timestamps=False
            )
        t = time.perf_counter()
        result = pipe.generate(
            audio, language="<|de|>", task="transcribe", return_timestamps=False
        )
        runtimes.append(time.perf_counter() - t)
        reference = refs[p.name]
        e = word_edits(reference, words(result.texts[0] if result.texts else ""))
        print(p.name, seconds, len(reference), e, round(runtimes[-1], 3), flush=True)
        errors += e
        n += len(reference)
        duration += seconds
    print(
        "seconds",
        duration,
        "word edits",
        errors,
        "reference words",
        n,
        "WER",
        round(errors / n, 4),
        "total inference s",
        round(sum(runtimes), 3),
        "median s",
        round(median(runtimes), 3),
    )


if __name__ == "__main__":
    main()
