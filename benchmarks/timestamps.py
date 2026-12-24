"""Check segment timestamps and silence behavior on an NPU with one public speech fixture."""

import argparse
import time
from pathlib import Path

from speech import read_pcm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("wav", type=Path)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    import openvino_genai as genai

    audio = read_pcm(args.wav)
    args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    pipe = genai.WhisperPipeline(
        str(args.model.resolve()), "NPU", CACHE_DIR=str(args.cache.resolve())
    )
    for name, signal, ts in [
        ("speech", audio, True),
        ("silence_5s", [0.0] * 80000, False),
        ("speech_2s", audio[:32000], False),
    ]:
        t = time.perf_counter()
        r = pipe.generate(
            signal, language="<|en|>", task="transcribe", return_timestamps=ts
        )
        if name == "silence_5s":
            print("zero-input response", repr(r.texts))
        print(
            name,
            round(time.perf_counter() - t, 3),
            "characters",
            len(str(r).strip()),
            "time spans",
            [(s.start_ts, s.end_ts) for s in (r.chunks or [])],
        )


if __name__ == "__main__":
    main()
