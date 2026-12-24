"""Measure PP-OCRv5 text detection and line recognition on synthetic UI text."""

import argparse
import statistics
import time
from pathlib import Path

import numpy as np
import openvino as ov
import yaml
from PIL import Image, ImageDraw, ImageFont

from speech import busy

LINES = (
    "Datei nicht gefunden",
    "Änderungen speichern?",
    "Zugriff verweigert",
    "Build failed at line 42",
    "Version 3.14.2",
    "Übernehmen",
    "Abgabe bis 15. März",
    "Fehlercode 0x80070005",
)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("font", type=Path)
    parser.add_argument("device", choices=["NPU", "CPU", "GPU"])
    args = parser.parse_args()
    core = ov.Core()
    det = args.models / "PP-OCRv5_mobile_det_onnx"
    rec = args.models / "latin_PP-OCRv5_mobile_rec_onnx"
    chars = (
        [""]
        + yaml.safe_load(rec.with_suffix(".yml").read_text())["PostProcess"][
            "character_dict"
        ]
        + [" "]
    )
    font = ImageFont.truetype(str(args.font), 26)
    page = Image.new("RGB", (640, 512), "white")
    inputs = []
    for i, line in enumerate(LINES):
        y = 64 * i
        ImageDraw.Draw(page).text((12, y + 6), line, fill="black", font=font)
        crop = page.crop((6, y, 18 + int(font.getlength(line)), y + 48))
        line_input = np.zeros((48, 384, 3), np.float32)
        if crop.width > line_input.shape[1]:
            parser.error("this font exceeds the 384-pixel input, use Noto Sans Regular")
        line_input[:, : crop.width] = np.asarray(crop, dtype=np.float32) / 127.5 - 1
        inputs.append(np.ascontiguousarray(line_input.transpose(2, 0, 1)[None]))
    x = (np.asarray(page, dtype=np.float32) / 255 - [0.485, 0.456, 0.406]) / [
        0.229,
        0.224,
        0.225,
    ]
    page_input = np.ascontiguousarray(x.transpose(2, 0, 1)[None], dtype=np.float32)
    print(ov.__version__, args.device, flush=True)
    for model, batch in ((det, [page_input]), (rec, inputs)):
        try:
            net = core.read_model(model.with_suffix(".onnx"))
            net.reshape({0: batch[0].shape})
            t = time.perf_counter()
            compiled = core.compile_model(
                net, args.device, {"PERFORMANCE_HINT": "LATENCY"}
            )
            print(
                model.name,
                compiled.get_property("EXECUTION_DEVICES"),
                "compile s",
                round(time.perf_counter() - t, 3),
                flush=True,
            )
            runtimes = []
            usage = []
            for _ in range(11):
                before = busy()
                t = time.perf_counter()
                outputs = [compiled(b)[0] for b in batch]
                runtimes.append((time.perf_counter() - t) * 1000)
                after = busy()
                if before is not None and after is not None:
                    usage.append((after - before) / 1000)
            print(
                "warm median ms",
                round(statistics.median(runtimes[1:]), 3),
                "accel0 busy ms",
                round(statistics.median(usage[1:]), 3) if usage else "n/a",
            )
            if model == rec:
                for line, res in zip(LINES, outputs):
                    ids = res[0].argmax(axis=-1)
                    text = "".join(
                        chars[k]
                        for j, k in enumerate(ids)
                        if k and (j == 0 or k != ids[j - 1])
                    )
                    print(text == line, repr(text))
            else:
                print(
                    "peak per band",
                    outputs[0].reshape(len(LINES), -1).max(axis=1).round(2),
                )
        except RuntimeError as err:
            print(model.name, str(err)[:600])
            raise


if __name__ == "__main__":
    run()
