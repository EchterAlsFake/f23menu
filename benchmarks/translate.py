"""Time single German UI strings with a locally extracted Argos DE-EN model."""

import argparse
import time
from pathlib import Path
from statistics import median

import ctranslate2
import sentencepiece

TEXTS = [
    "Datei nicht gefunden",
    "Änderungen speichern?",
    "Zugriff verweigert",
    "Version 3.14.2",
    "Übernehmen",
    "Abgabe bis 15. März",
    "Fehlercode 0x80070005",
    "Die Datei konnte nicht gespeichert werden. Überprüfen Sie die Zugriffsrechte.",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    t = time.perf_counter()
    sp = sentencepiece.SentencePieceProcessor(
        model_file=str(args.model / "sentencepiece.model")
    )
    tr = ctranslate2.Translator(
        str(args.model / "model"), device="cpu", compute_type="int8", intra_threads=4
    )
    print(
        ctranslate2.__version__,
        sentencepiece.__version__,
        tr.compute_type,
        "load s",
        round(time.perf_counter() - t, 3),
    )
    for beam in [1, 4]:
        medians = []
        for text in TEXTS:
            times = []
            for _ in range(6):
                t = time.perf_counter()
                tokens = sp.encode(text, out_type=str)
                result = tr.translate_batch(
                    [tokens], beam_size=beam, max_decoding_length=96
                )
                answer = sp.decode(result[0].hypotheses[0])
                times.append(1000 * (time.perf_counter() - t))
            medians.append(median(times[1:]))
            print(beam, text, "->", answer, round(medians[-1], 1))
        print("median of warm medians ms", round(median(medians), 1))


if __name__ == "__main__":
    main()
