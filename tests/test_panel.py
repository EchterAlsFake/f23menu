from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from f23menu import desktop
from f23menu.controller import Controller
from f23menu.window import Window


def test_menu_keyboard_and_cancel(app):
    panel = Window(width=350)
    choices = []
    panel.action.connect(choices.append)
    panel.show()
    app.processEvents()
    QTest.keyClick(panel.rows[0], Qt.Key_Down)
    assert panel.rows[1].hasFocus()
    QTest.keyClick(panel.rows[1], Qt.Key_Return)
    for key in (Qt.Key_T, Qt.Key_D, Qt.Key_A):
        QTest.keyClick(panel, key)
    assert choices == ["ocr", "translate", "dictate", "audio"]
    panel.hide()


def test_panel_keeps_text_plain_and_invalidates_old_translation(app):
    panel = Window()
    panel.result("<b>plain</b>", translate=True)
    assert panel.source.toPlainText() == "<b>plain</b>"
    panel.target.setPlainText("old")
    panel.primary.setEnabled(True)
    panel.source.setPlainText("new")
    assert not panel.primary.isEnabled()
    assert panel.retry.isEnabled() and not panel.target.toPlainText()


def test_caption_updates_do_not_duplicate_text(app):
    panel = Window()
    panel.recording(True, "Output")
    panel.append("Today", True)
    panel.append("Today is", True)
    panel.append("Today is Monday.")
    panel.append("Next phrase.")
    assert panel.transcript.toPlainText().strip() == "Today is Monday.\nNext phrase."


def test_recording_toggle_stops_for_review(app, monkeypatch):
    c = Controller()
    sent = []
    monkeypatch.setattr(c, "request", lambda op: sent.append(op))
    c.ui.recording(False, "Mic")
    c.mode = "recording"
    c.output = False
    c.command("toggle")
    c.command("toggle")
    assert c.mode == "finishing" and sent == ["finish"]
    c.receive("phrase", text="Draft.", device="CPU")
    c.receive("finished")
    assert c.mode == "review" and c.ui.source.toPlainText() == "Draft."
    c.dismiss()
    c.shutdown()


def test_lock_discards_recording(app, monkeypatch):
    import time

    c = Controller()
    c.mode = "recording"
    c.ui.recording(True, "Output")
    c.start_time = time.monotonic()
    c.boot_offset = time.clock_gettime(time.CLOCK_BOOTTIME) - c.start_time
    monkeypatch.setattr(desktop, "locked", lambda: True)
    c.tick()
    assert c.mode == "idle" and not c.ui.isVisible()
    c.shutdown()
