"""Time local OpenVINO GenAI Whisper inference. Pass a model directory, device and mono 16 kHz PCM16 WAV."""

import argparse
import json
import statistics
import time
import wave
from pathlib import Path


def busy():
    """System-wide accelerator busy time in microseconds on the test host."""
    try:
        return int(Path("/sys/class/accel/accel0/device/npu_busy_time_us").read_text())
    except (OSError, ValueError):
        return None


def read_pcm(path):
    import numpy as np

    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (16000, 1, 2):
            raise ValueError("expected 16 kHz mono PCM16")
        return (
            np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype("float32")
            / 32768
        ).tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("device", choices=("CPU", "GPU", "NPU"))
    parser.add_argument("wav", type=Path)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--cache",
        type=Path,
        help="Optional OpenVINO cache directory for compiled models",
    )
    parser.add_argument("--language", default="en")
    parser.add_argument(
        "--show-text",
        action="store_true",
        help="Print last transcript. For public test fixtures only.",
    )
    args = parser.parse_args()
    import openvino as ov
    import openvino_genai as genai

    audio = read_pcm(args.wav)
    if not audio or args.runs < 1:
        parser.error("use nonempty audio and at least one warm run")
    settings = {}
    if args.cache:
        args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        settings["CACHE_DIR"] = str(args.cache.resolve())
    start = time.perf_counter()
    pipe = genai.WhisperPipeline(str(args.model.resolve()), args.device, **settings)
    load = time.perf_counter() - start
    cfg = pipe.get_generation_config()
    cfg.language = f"<|{args.language}|>"
    cfg.task = "transcribe"
    cfg.return_timestamps = False
    times = []
    npu_ms = []
    cpu_times = []
    for _ in range(args.runs + 1):
        before = busy()
        cpu = time.process_time()
        start = time.perf_counter()
        result = pipe.generate(audio, cfg)
        times.append(round((time.perf_counter() - start) * 1000, 2))
        cpu_times.append(round((time.process_time() - cpu) * 1000, 2))
        after = busy()
        if before is not None and after is not None:
            npu_ms.append((after - before) / 1000)
    stats = {
        "openvino": ov.__version__,
        "genai": genai.__version__,
        "model": args.model.name,
        "device": args.device,
        "duration_s": len(audio) / 16000,
        "init_s": round(load, 3),
        "first_ms": times[0],
        "warm_ms": times[1:],
        "median_ms": statistics.median(times[1:]),
        "warm_process_cpu_ms": statistics.median(cpu_times[1:]),
        "warm_accel0_busy_ms": statistics.median(npu_ms[1:])
        if len(npu_ms) == len(times)
        else None,
    }
    if args.show_text:
        stats["text"] = str(result)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
