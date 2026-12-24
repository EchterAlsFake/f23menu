"""Text detection, recognition and offline translation. Imported only in the worker."""

import os
import re
from itertools import groupby

import cv2
import numpy as np
import openvino as ov
import yaml

from .models import CACHE, PAIRS, ROOT, Problem

EDGE = 960
WIDTH = 640


def boxes(prob, scale, w, h):
    """Expand connected text kernels and group words on the same baseline."""
    contours, _ = cv2.findContours(
        (prob > 0.3).astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    rects = []
    for c in contours:
        x, y, a, b = cv2.boundingRect(c)
        if min(a, b) < 3 or prob[y : y + b, x : x + a].max() < 0.6:
            continue
        pad = 0.55 * b
        left = max(0, int((x - pad) / scale))
        right = min(w, int((x + a + pad) / scale))
        top = max(0, int((y - pad) / scale))
        bottom = min(h, int((y + b + pad) / scale))
        if right > left and bottom > top:
            rects.append((left, top, right, bottom))
    if len(rects) > 500:
        raise Problem("Select a smaller area with fewer lines.")
    rows = []
    for x, y, r, b in sorted(rects, key=lambda a: a[1] + a[3]):
        mid = (y + b) / 2
        if not rows or mid - rows[-1][0] > 0.4 * (b - y):
            rows.append((mid, []))
        rows[-1][1].append((x, y, r, b))
    return [sorted(row) for _, row in rows]


class OCR:
    def __init__(self):
        cv2.setNumThreads(2)
        core = ov.Core()
        choice = os.getenv("F23MENU_OCR_DEVICE", "NPU").upper()
        self.chars = (
            [""]
            + yaml.safe_load((ROOT / "rec.yml").read_text())["PostProcess"]["character_dict"]
            + [" "]
        )

        def compile_net(name, shape, device):
            net = core.read_model(ROOT / name)
            net.reshape({0: shape})
            # A re-imported GPU detector graph dropped the right half of the frame on Arc 140V.
            config = {"PERFORMANCE_HINT": "LATENCY"}
            if device != "GPU":
                config["CACHE_DIR"] = str(CACHE / "ocr")
            return core.compile_model(net, device, config)

        for device in dict.fromkeys((choice, "CPU")):
            try:
                self.det = compile_net("det.onnx", [1, 3, EDGE, EDGE], device)
                self.rec = compile_net("rec.onnx", [1, 3, 48, WIDTH], device)
                self.device = device
                return
            except RuntimeError:
                if device == "CPU":
                    raise Problem("Cannot load OCR models. Run f23menu setup ocr.") from None

    def recognize(self, crop):
        h, w = crop.shape[:2]
        width = max(1, min(WIDTH, round(w * 48 / h)))
        inp = np.zeros((48, WIDTH, 3), np.float32)
        inp[:, :width] = cv2.resize(crop, (width, 48)).astype(np.float32) / 127.5 - 1
        scores = self.rec(np.ascontiguousarray(inp.transpose(2, 0, 1)[None]))[0][0]
        ids = scores.argmax(-1)
        if not ids.any() or scores.max(-1)[ids != 0].mean() < 0.55:
            return ""
        return "".join(self.chars[k] for k, _ in groupby(ids) if k).strip()

    def read(self, png):
        image = cv2.imdecode(np.frombuffer(png, dtype="uint8"), cv2.IMREAD_COLOR)
        if image is None:
            raise Problem("Cannot read the capture. Select a different region.")
        h, w = image.shape[:2]
        scale = min(EDGE / max(w, h), 3)
        rw, rh = max(1, round(w * scale)), max(1, round(h * scale))
        frame = np.zeros((EDGE, EDGE, 3), np.float32)
        frame[:rh, :rw] = (
            cv2.resize(image, (rw, rh)).astype(np.float32) / 255 - [0.485, 0.456, 0.406]
        ) / [0.229, 0.224, 0.225]
        prob = self.det(np.ascontiguousarray(frame.transpose(2, 0, 1)[None]))[0][0, 0, :rh, :rw]
        rows = boxes(prob, scale, w, h)
        if not rows and 1.4 < w / h < 25:
            # Very tight single-line selections can leave no detectable margin.
            rows = [[(0, 0, w, h)]]
        text = []
        for row in rows:
            words = []
            for x, y, r, b in row:
                crop = image[y:b, x:r]
                if cv2.mean(crop)[0] < 110:
                    crop = 255 - crop
                word = self.recognize(crop)
                if word:
                    words.append(word)
            if words:
                text.append(" ".join(words))
        if not text:
            raise Problem("No text found. Try a tighter region with larger Latin text.")
        return "\n".join(text)


class Translator:
    def __init__(self, pair):
        import ctranslate2
        import sentencepiece

        if pair not in PAIRS:
            raise Problem("Invalid translation direction.")
        self.pair = pair
        self.sp = sentencepiece.SentencePieceProcessor(
            model_file=str(ROOT / pair / "sentencepiece.model")
        )
        self.model = ctranslate2.Translator(
            str(ROOT / pair / "model"), device="cpu", compute_type="int8", intra_threads=4
        )

    def translate(self, text):
        if not text.strip():
            raise Problem("Enter some text to translate.")
        if len(text) > 12000:
            raise Problem("Select less than 12,000 characters.")
        lines = text.splitlines()
        encoded = [self.sp.encode(line, out_type=str) for line in lines]
        if max(map(len, encoded)) > 400:
            raise Problem("Split long paragraphs into shorter lines before translating.")
        indices = [i for i, tokens in enumerate(encoded) if tokens]
        for offset in range(0, len(indices), 16):
            idx = indices[offset : offset + 16]
            translated = self.model.translate_batch(
                [encoded[i] for i in idx], beam_size=1, max_decoding_length=512
            )
            for i, res in zip(idx, translated):
                source = lines[i].strip()
                if self.pair == "de_en" and source == "Übernehmen":
                    lines[i] = "Apply"
                elif not re.fullmatch(r"(?:https?://\S+|0x[0-9a-fA-F]+|/\S+)", source):
                    lines[i] = self.sp.decode(res.hypotheses[0])
        return "\n".join(lines)
