"""Keep the GUI responsive while capture and inference run in child processes."""

import base64
import json
import os
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QSettings, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog

from . import desktop
from .models import LANGS, PAIRS, Problem, check
from .window import Window


def encode(data):
    return base64.b64encode(data).decode("ascii")


def dispose(process):
    if process:
        if process.state() != QProcess.NotRunning:
            process.kill()
            process.waitForFinished(600)
        process.deleteLater()


class Controller(QObject):
    def __init__(self):
        super().__init__()
        self.ui = Window()
        self.settings = QSettings("f23menu", "preferences")
        for key, options in (("pair", PAIRS), ("lang", LANGS)):
            value = os.getenv(
                "F23MENU_PAIR" if key == "pair" else "F23MENU_LANGUAGE"
            ) or self.settings.value(key)
            if value in options:
                setattr(self.ui, key, value)
        self.ui.menu()
        self.ui.changed.connect(self.preferences)
        self.ui.action.connect(self.command)
        self.ui.cancel.connect(self.dismiss)
        self.ui.stop.connect(self.stop)
        self.ui.translate.connect(self.translate)
        self.ui.copy.connect(self.copy)
        self.ui.save.connect(self.save)
        self.proc = self.worker = self.clip = None
        self.mode = "idle"
        self.png = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setInterval(1000)
        self.expire = QTimer(self)
        self.expire.setSingleShot(True)
        self.expire.setInterval(120_000)
        self.expire.timeout.connect(QApplication.quit)
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    def preferences(self):
        self.settings.setValue("lang", self.ui.lang)
        self.settings.setValue("pair", self.ui.pair)

    def show(self):
        self.ui.show()
        if QApplication.platformName() == "xcb":
            self.ui.raise_()
        self.ui.activateWindow()
        self.expire.stop()

    def cancel_proc(self):
        proc, self.proc = self.proc, None
        dispose(proc)

    def abort(self):
        self.timer.stop()
        self.cancel_proc()
        if self.mode not in ("idle", "menu", "review", "error"):
            worker, self.worker = self.worker, None
            dispose(worker)
        self.mode = "idle"
        self.png = None

    def shutdown(self):
        self.abort()
        worker, self.worker = self.worker, None
        dispose(worker)
        dispose(self.clip)

    def dismiss(self):
        self.abort()
        self.ui.hide()
        self.ui.menu()
        self.expire.start()

    def fail(self, message):
        self.abort()
        self.mode = "error"
        self.ui.message("Couldn’t finish", message)
        self.show()

    def command(self, action):
        if action == "quit":
            QApplication.quit()
            return
        if action == "toggle":
            if self.mode == "recording":
                self.stop()
                return
            if self.mode == "finishing":
                return
            if self.mode != "idle":
                self.dismiss()
                return
            action = "menu"
        elif self.mode in ("recording", "finishing", "preparing") and action != "menu":
            if self.mode == "recording":
                self.stop()
            return
        self.abort()
        self.mode = action
        if action == "menu":
            self.ui.menu()
            self.show()
            return
        try:
            check(action, self.ui.pair)
            if desktop.locked():
                raise Problem("Unlock the desktop first.")
            if action in ("ocr", "translate"):
                self.ui.hide()
                self.expire.stop()
                self.tool("slurp", ["-f", "%x,%y %wx%h"], self.selected)
            else:
                self.begin(action == "audio")
        except (Problem, KeyError, ValueError) as error:
            self.fail(
                str(error) if isinstance(error, Problem) else "Cannot confirm desktop status."
            )

    def tool(self, command, args, callback):
        if not shutil.which(command):
            self.fail(f"Install {command} to capture screen text.")
            return
        p = self.proc = QProcess(self)

        def done(code, status):
            if self.proc is not p:
                return
            self.proc = None
            result = bytes(p.readAllStandardOutput())
            err = bytes(p.readAllStandardError()).strip().lower()
            p.deleteLater()
            if code != 0 or not result:
                if command == "slurp" and code == 1 and (not err or b"cancel" in err):
                    self.dismiss()
                else:
                    self.fail(f"{command} could not capture this region. Check Wayland support.")
                return
            try:
                callback(result)
            except (ValueError, Problem):
                self.fail("Cannot use that selection. Try again.")

        p.finished.connect(done)
        p.errorOccurred.connect(
            lambda e: (
                self.fail(f"Couldn’t start {command}.")
                if self.proc is p and e == QProcess.FailedToStart
                else None
            )
        )
        p.start(command, args)

    def selected(self, data):
        area = desktop.rectangle(data.decode())
        self.tool("grim", ["-g", area, "-"], self.captured)

    def captured(self, png):
        if len(png) > 32 * 1024 * 1024:
            raise Problem("Select a smaller area.")
        self.png = png
        self.ui.message("Reading screen", "Finding text in the selected region…", True)
        self.show()
        self.request(self.mode, data=encode(png), pair=self.ui.pair)

    def translate(self, text):
        self.mode = "translate_text"
        self.ui.retry.setEnabled(False)
        self.ui.source.setReadOnly(True)
        self.ui.status.setText("Translating…")
        self.request("translate_text", pair=self.ui.pair, text=text)

    def begin(self, output):
        if not shutil.which("parec"):
            raise Problem("Install parec and the PipeWire PulseAudio service.")
        self.source = desktop.resolve(output)
        self.output = output
        self.mode = "preparing"
        self.ui.recording(output, self.source.label)
        self.ui.finish.setEnabled(False)
        self.ui.note.setText("Preparing local speech recognition. Capture has not started.")
        self.ui.fit()
        self.show()
        self.pending = 0
        self.request("start", live=output, lang=self.ui.lang)

    def record(self, device):
        try:
            if desktop.locked() or self.source != desktop.resolve(self.output):
                raise Problem("Desktop or audio source changed. Try again.")
        except (Problem, KeyError, ValueError):
            self.fail("Desktop or audio source changed. Try again.")
            return
        self.mode = "recording"
        self.ui.status.setText("Recording · " + device)
        self.ui.note.setText(
            "All apps playing on this output are included."
            if self.output
            else "Press the shortcut again to finish."
        )
        self.ui.finish.setEnabled(True)
        self.ui.finish.setFocus()
        self.ui.fit()
        p = self.proc = QProcess(self)
        p.readyReadStandardOutput.connect(lambda: self.audio(p) if self.proc is p else None)
        p.finished.connect(lambda *_: self.interrupted(p))
        p.errorOccurred.connect(lambda *_: self.interrupted(p))
        self.start_time = time.monotonic()
        self.boot_offset = time.clock_gettime(time.CLOCK_BOOTTIME) - self.start_time
        p.start("parec", self.source.arguments())
        self.timer.start()

    def interrupted(self, p):
        if p is self.proc:
            self.stop("Audio disconnected.")

    def tick(self):
        now = time.monotonic()
        seconds = int(now - self.start_time)
        self.ui.clock.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")
        try:
            if (
                time.clock_gettime(time.CLOCK_BOOTTIME) - now - self.boot_offset > 0.5
                or desktop.locked()
            ):
                self.dismiss()
                return
            desktop.guard(self.source, self.output, self.proc.processId())
        except (Problem, ValueError, KeyError):
            self.stop("Audio route unavailable or changed.")
            return
        if seconds >= 3600:
            self.stop("One-hour session limit reached.")

    def audio(self, p):
        import array

        raw = bytes(p.readAllStandardOutput())
        if not raw:
            return
        if self.pending + len(raw) > 32000 * 45:
            self.stop("Processing fell behind. Last audio discarded.")
            return
        self.pending += len(raw)
        samples = array.array("h", raw[: len(raw) // 2 * 2])
        peak = max((abs(x) for x in samples), default=0)
        self.ui.bars.setValue(min(100, int(100 * (peak / 32768) ** 0.55)))
        self.request("audio", data=encode(raw))

    def stop(self, reason=""):
        if self.mode != "recording":
            return
        self.timer.stop()
        self.mode = "finishing"
        self.cancel_proc()
        self.reason = reason
        self.ui.status.setText("Finishing…")
        self.ui.note.setText(reason or "Capture stopped. Finishing the last phrase…")
        self.ui.finish.setEnabled(False)
        self.request("finish")

    def request(self, op, **args):
        if not self.worker:
            p = self.worker = QProcess(self)
            p.setStandardErrorFile(QProcess.nullDevice())
            p.readyReadStandardOutput.connect(lambda: self.read(p))
            p.finished.connect(lambda *_: self.failed_worker(p))
            p.errorOccurred.connect(lambda *_: self.failed_worker(p))
            p.start(sys.executable, ["-I", "-u", "-m", "f23menu.worker"])
        self.worker.write((json.dumps({"op": op, **args}) + "\n").encode())

    def failed_worker(self, p):
        if self.worker is p:
            self.worker = None
            p.deleteLater()
            if self.mode not in ("idle", "menu", "review", "error"):
                self.fail("Inference process exited. Check f23menu doctor and retry.")

    def read(self, p):
        while self.worker is p and p.canReadLine():
            try:
                event = json.loads(bytes(p.readLine()))
                self.receive(**event)
            except (ValueError, KeyError):
                self.fail("Invalid response from local inference.")

    def receive(self, event, **msg):
        if event == "error":
            self.fail(msg["message"])
        elif event == "recognized":
            translating = self.mode == "translate"
            self.ui.result(msg["text"], self.png, translating)
            self.ui.status.setText("Translating…" if translating else msg["device"])
            if translating:
                self.ui.source.setReadOnly(True)
            else:
                self.mode = "review"
        elif event == "translated":
            self.mode = "review"
            self.ui.source.setReadOnly(False)
            self.ui.target.setPlainText(msg["text"])
            self.ui.primary.setEnabled(True)
            self.ui.primary.setFocus()
            self.ui.status.setText("Local")
        elif event == "ready":
            self.record(msg["device"])
        elif event == "ack":
            self.pending -= msg["size"]
        elif event in ("draft", "phrase"):
            self.ui.append(msg["text"], event == "draft")
            if self.mode == "recording":
                self.ui.status.setText("Recording · " + msg["device"])
        elif event == "finished":
            text = self.ui.transcript.toPlainText().strip()
            self.mode = "review"
            if text:
                self.ui.result(
                    text if self.output else " ".join(text.splitlines()), title="Transcript"
                )
                if self.reason:
                    self.ui.status.setText("Interrupted")
                    self.ui.status.setToolTip(self.reason)
            else:
                self.ui.message(
                    "No transcript",
                    self.reason or "No speech detected. Check the source and try again.",
                )
            self.show()

    def copy(self, text):
        if not text.strip() or self.clip:
            return
        if not shutil.which("wl-copy"):
            self.ui.status.setText("Install wl-clipboard")
            return
        p = self.clip = QProcess(self)

        def done(code, *_):
            if self.clip is p:
                self.clip = None
                p.deleteLater()
                if self.mode == "review":
                    self.ui.status.setText("Copied" if code == 0 else "Copy failed")

        p.finished.connect(done)
        p.errorOccurred.connect(lambda *_: done(1))
        p.start("wl-copy", ["--type", "text/plain;charset=utf-8"])
        p.write(text.encode())
        p.closeWriteChannel()

    def save(self):
        path, _ = QFileDialog.getSaveFileName(
            self.ui, "Save reviewed text", "capture.txt", "Text (*.txt)"
        )
        if path and self.mode == "review":
            try:
                Path(path).write_text(self.ui.source.toPlainText(), encoding="utf-8")
                self.ui.status.setText("Saved")
            except OSError:
                self.ui.status.setText("Save failed")
