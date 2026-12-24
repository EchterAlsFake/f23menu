"""Streaming 16 kHz PCM segmentation and local speech recognition."""

import os
from collections import deque

import numpy as np
import openvino_genai as genai

from .models import CACHE, LANGS, ROOT, Problem

FRAME = 512
FRAME_BYTES = 2 * FRAME


class Silero:
    """One recurrent VAD state per audio session."""

    def __init__(self):
        import onnxruntime as rt

        opts = rt.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = 1
        self.model = rt.InferenceSession(
            str(ROOT / "silero.onnx"), opts, providers=["CPUExecutionProvider"]
        )
        self.state = np.zeros((2, 1, 128), np.float32)
        self.context = np.zeros(64, np.float32)
        self.rate = np.array(16000, dtype=np.int64)

    def __call__(self, frame):
        samples = np.concatenate((self.context, frame))
        out, self.state = self.model.run(
            None, {"input": samples[None], "sr": self.rate, "state": self.state}
        )
        self.context = frame[-64:].copy()
        return float(out.item())


class Segments:
    """Keep 256 ms of pre-roll, close on a pause and bound continuous speech."""

    def __init__(self, detect, decode, partial, pause_frames=16):
        self.detect = detect
        self.decode = decode
        self.partial = partial
        self.pause_frames = pause_frames
        self.pending = b""
        self.pre = deque(maxlen=8)
        self.active = []
        self.voiced = self.quiet = 0

    def feed(self, data):
        data = self.pending + data
        size = len(data) // FRAME_BYTES * FRAME_BYTES
        self.pending = data[size:]
        for raw in np.frombuffer(data[:size], dtype="<i2").reshape(-1, FRAME):
            frame = raw.astype(np.float32) / 32768
            prob = self.detect(frame)
            if not self.active:
                self.pre.append(frame)
                self.voiced = self.voiced + 1 if prob >= 0.5 else 0
                if self.voiced >= 3:
                    self.active = list(self.pre)
                    self.pre.clear()
                continue
            self.active.append(frame)
            self.quiet = self.quiet + 1 if prob < 0.35 else 0
            if self.quiet >= self.pause_frames or len(self.active) >= 625:
                self.flush()
            elif self.partial and len(self.active) % 88 == 0:
                self.decode(np.concatenate(self.active), True)

    def flush(self):
        if self.active:
            self.decode(np.concatenate(self.active), False)
        self.active = []
        self.voiced = self.quiet = 0

    def finish(self):
        if self.pending:
            self.feed(bytes([0]) * (FRAME_BYTES - len(self.pending)))
        self.flush()
        self.pre.clear()


class Whisper:
    def __init__(self):
        self.load(os.getenv("F23MENU_SPEECH_DEVICE", "NPU").upper())

    def load(self, device):
        for target in dict.fromkeys((device, "CPU")):
            try:
                self.pipe = genai.WhisperPipeline(
                    str(ROOT / "small"), target, CACHE_DIR=str(CACHE / "small")
                )
                self.device = target
                return
            except RuntimeError:
                if target == "CPU":
                    raise Problem("Speech model unavailable. Run f23menu setup speech.") from None

    def transcribe(self, samples, lang):
        if lang not in LANGS:
            raise Problem("Select a supported speech language.")
        config = {"task": "transcribe", "return_timestamps": False}
        if lang != "auto":
            config["language"] = f"<|{lang}|>"
        try:
            result = self.pipe.generate(samples.tolist(), **config)
        except RuntimeError:
            if self.device == "CPU":
                raise
            self.load("CPU")
            result = self.pipe.generate(samples.tolist(), **config)
        return result.texts[0].strip() if result.texts else ""
