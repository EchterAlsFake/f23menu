"""Private, ordered pipe protocol. All model imports happen outside the GUI."""

import base64
import json
import sys

from .models import CACHE, Problem, check, private_runtime


def send(event, **fields):
    print(json.dumps({"event": event, **fields}), flush=True)


class Worker:
    def __init__(self):
        CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.ocr = self.translator = self.speech = self.session = None

    def handle(self, op, **args):
        if op in ("ocr", "translate"):
            from .vision import OCR

            check(op, args.get("pair"))
            if not self.ocr:
                self.ocr = OCR()
            source = self.ocr.read(base64.b64decode(args["data"]))
            send("recognized", text=source, device=self.ocr.device)
            if op == "ocr":
                return
            args["text"] = source
            op = "translate_text"
        if op == "translate_text":
            from .vision import Translator

            pair = args["pair"]
            check(op, pair)
            if not self.translator or self.translator.pair != pair:
                self.translator = Translator(pair)
            send("translated", text=self.translator.translate(args["text"]))
        elif op == "start":
            from .speech import Segments, Silero, Whisper

            check("dictate", None)
            if not self.speech:
                self.speech = Whisper()

            def decode(samples, draft):
                text = self.speech.transcribe(samples, args["lang"])
                send("draft" if draft else "phrase", text=text, device=self.speech.device)

            # Reduce repeated decoding on CPU and keep short dictation phrases together.
            cpu = self.speech.device == "CPU"
            self.session = Segments(
                Silero(),
                decode,
                args["live"] and not cpu,
                pause_frames=40 if cpu else (16 if args["live"] else 28),
            )
            send("ready", device=self.speech.device)
        elif op == "audio":
            block = base64.b64decode(args["data"])
            self.session.feed(block)
            send("ack", size=len(block))
        elif op == "finish":
            self.session.finish()
            self.session = None
            send("finished")
        else:
            raise Problem("Unknown operation.")


def main():
    private_runtime()
    worker = Worker()
    for line in sys.stdin.buffer:
        try:
            worker.handle(**json.loads(line))
            del line
        except Problem as error:
            send("error", message=str(error))
            return
        except Exception:
            # Never include user text, audio, process arguments or file paths in logs.
            send(
                "error",
                message="Local processing failed. Run f23menu doctor and check your models.",
            )
            return


if __name__ == "__main__":
    main()
