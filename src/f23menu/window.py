"""Keyboard-first Qt panel. All captured and generated text stays plain."""

import os

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap, QTextCursor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .models import LANGS, PAIRS

ACTIONS = {
    "translate": ("T", "Translate screen", "Select a region to translate"),
    "ocr": ("C", "Copy text", "Extract text from a screen region"),
    "dictate": ("D", "Dictate", "Transcribe your microphone"),
    "audio": ("A", "Transcribe output", "Caption audio playing on this device"),
}

GLYPHS = {
    "translate": '<path d="M3 5h12M9 2v3M5 8q2 5 7 8M13 5q-1 8-10 13M12 21l4.5-11L21 21M14 17h5"/>',
    "ocr": '<path d="M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3m0 8v3q0 2-2 2h-3M8 21H5q-2 0-2-2v-3M8 8h8m-4 0v8m-2 0h4"/>',
    "dictate": '<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0m-7 7v4M9 22h6"/>',
    "audio": '<path d="M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4"/>',
    "close": '<path d="M6 6l12 12M6 18L18 6"/>',
    "back": '<path d="M20 12H4m7-7-7 7 7 7"/>',
    "copy": '<rect x="8" y="8" width="13" height="13" rx="3"/><path d="M4.5 15H4a1 1 0 0 1-1-1V5q0-2 2-2h9q2 0 2 2"/>',
    "logo": '<path d="M5 14V8q0-3 3-3h6M10 19h6q3 0 3-3v-6M5 19l14-14" stroke-width="2.6"/>',
}


def glyph(name, color, size=21):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{GLYPHS[name]}</svg>'
    pic = QPixmap(size * 2, size * 2)
    pic.fill(Qt.transparent)
    painter = QPainter(pic)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pic.setDevicePixelRatio(2)
    return pic


def label(text, name=""):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(name)
    return widget


def button(text, callback, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(callback)
    return b


class Picker(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(), 1.6, Qt.SolidLine, Qt.RoundCap))
        x, y = self.width() - 16, self.height() // 2
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)
        painter.end()


def combo(mapping, selection):
    box = Picker()
    for key, text in mapping.items():
        box.addItem(text, key)
    box.setCurrentIndex(max(0, box.findData(selection)))
    box.setCursor(Qt.PointingHandCursor)
    return box


def line(layout):
    rule = QFrame()
    rule.setObjectName("rule")
    rule.setFixedHeight(1)
    layout.addWidget(rule)


class Window(QWidget):
    action = Signal(str)
    cancel = Signal()
    stop = Signal()
    copy = Signal(str)
    translate = Signal(str)
    save = Signal()
    changed = Signal()

    def __init__(self, width=None):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("f23menu")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAccessibleName("f23menu local tools")
        self.limit = width or QApplication.primaryScreen().availableGeometry().width() - 24
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.pair = os.getenv("F23MENU_PAIR", "de_en")
        self.lang = os.getenv("F23MENU_LANGUAGE", "auto")
        self.screen_name = ""
        self.rows = []
        self.page = None
        self.theme()
        self.menu()

    def theme(self):
        choice = os.getenv("F23MENU_THEME", "auto")
        dark = choice == "dark" or (
            choice == "auto" and QApplication.palette().window().color().lightness() < 128
        )
        if dark:
            bg, fg, sub, edge, tile, hover, accent, active, ink, muted = (
                "#191d24",
                "#f3f5fa",
                "#b1bac8",
                "#3b4350",
                "#252b35",
                "#2d3542",
                "#88ddd2",
                "#203b3d",
                "#092e2c",
                "#ffaea2",
            )
        else:
            bg, fg, sub, edge, tile, hover, accent, active, ink, muted = (
                "#fafbfc",
                "#19212d",
                "#506072",
                "#d3dae2",
                "#edf1f6",
                "#e7edf3",
                "#006e66",
                "#def4f0",
                "#ffffff",
                "#a13628",
            )
        self.accent, self.fg, self.ink = accent, fg, ink
        self.setWindowIcon(QIcon(glyph("logo", accent, 36)))
        self.setStyleSheet(f"""
        QWidget {{color:{fg};font-size:14px;}}
        QFrame#panel {{background:{bg};border:1px solid {edge};border-radius:20px;}}
        QLabel {{background:transparent;}}
        QLabel#heading {{font-size:18px;font-weight:650;}}
        QLabel#name {{font-size:15px;font-weight:600;}}
        QLabel#hint {{color:{sub};font-size:13px;}}
        QLabel#brand {{background:{accent};border-radius:10px;}}
        QLabel#status {{color:{accent};font-size:12px;font-weight:600;}}
        QLabel#warning {{color:{muted};font-weight:550;}}
        QLabel#key {{background:{tile};border:1px solid {edge};border-radius:6px;color:{fg};font-size:12px;font-weight:600;}}
        QFrame#rule {{background:{edge};}}
        QPushButton,QComboBox {{background:{tile};border:1px solid transparent;border-radius:9px;font-weight:550;padding:8px 12px;}}
        QComboBox {{font-size:13px;padding:7px;}}
        QComboBox::drop-down {{border:0;width:24px;}}
        QComboBox QAbstractItemView {{background:{bg};color:{fg};selection-background-color:{active};selection-color:{fg};}}
        QPushButton:hover,QComboBox:hover {{background:{hover};}}
        QPushButton#tool,QPushButton#row {{background:transparent;border-radius:12px;padding:0;}}
        QPushButton#tool:hover,QPushButton#row:hover {{background:{hover};}}
        QPushButton#row:focus {{background:{active};border:2px solid {accent};}}
        QPushButton:focus,QPushButton#tool:focus,QComboBox:focus,QTextEdit:focus {{border:1px solid {accent};}}
        QPushButton#primary {{background:{accent};color:{ink};font-weight:650;}}
        QPushButton#primary:focus,QPushButton#primary:hover {{border:2px solid {fg};padding:7px 11px;}}
        QPushButton:disabled,QPushButton#primary:disabled {{background:{tile};color:{sub};}}
        QTextEdit {{background:{tile};color:{fg};border:1px solid {edge};border-radius:10px;padding:8px;selection-background-color:{accent};selection-color:{ink};}}
        QProgressBar {{background:{tile};border-radius:3px;}}
        QProgressBar::chunk {{background:{accent};border-radius:3px;}}
        QScrollBar:vertical {{background:{tile};width:8px;}}
        QScrollBar::handle:vertical {{background:{sub};border-radius:4px;min-height:20px;}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        """)

    def start(self, name, title, width=488):
        self.screen_name = name
        if self.page:
            self.outer.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = QFrame()
        self.page.setObjectName("panel")
        self.outer.addWidget(self.page)
        self.layout_box = QVBoxLayout(self.page)
        self.layout_box.setContentsMargins(18, 16, 18, 18)
        self.layout_box.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        if name == "menu":
            logo = label("", "brand")
            logo.setPixmap(glyph("logo", self.ink, 24))
            logo.setAlignment(Qt.AlignCenter)
            logo.setFixedSize(34, 34)
            top.addWidget(logo)
        else:
            top.addWidget(
                self.icon_button("back", "Back to menu", lambda: self.action.emit("menu"))
            )
        top.addWidget(label(title, "heading"))
        top.addStretch()
        self.status = label("Local", "status")
        top.addWidget(self.status)
        top.addWidget(self.icon_button("close", "Close", self.cancel.emit))
        self.layout_box.addLayout(top)
        line(self.layout_box)
        self.setFixedWidth(min(width, self.limit))

    def icon_button(self, name, hint, callback):
        b = button("", callback, "tool")
        b.setIcon(QIcon(glyph(name, self.fg, 20)))
        b.setIconSize(QSize(20, 20))
        b.setFixedSize(34, 34)
        b.setToolTip(hint)
        b.setAccessibleName(hint)
        return b

    def fit(self):
        self.layout_box.activate()
        self.outer.activate()
        self.setFixedHeight(self.layout_box.sizeHint().height() + 2)

    def menu(self):
        self.start("menu", "f23menu", 448)
        self.status.setText("On device")
        rows = QVBoxLayout()
        rows.setSpacing(3)
        self.rows = []
        for action, (key, title, hint) in ACTIONS.items():
            b = button("", lambda checked=False, a=action: self.action.emit(a), "row")
            b.setAccessibleName(title)
            b.setAccessibleDescription(hint)
            b.installEventFilter(self)
            box = QHBoxLayout(b)
            box.setContentsMargins(14, 9, 14, 9)
            box.setSpacing(13)
            mark = label("")
            mark.setPixmap(glyph(action, self.accent, 23))
            box.addWidget(mark)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(title, "name"))
            subtitle = label(hint, "hint")
            subtitle.setWordWrap(True)
            col.addWidget(subtitle)
            box.addLayout(col, 1)
            cap = label(key, "key")
            cap.setAlignment(Qt.AlignCenter)
            cap.setFixedSize(26, 25)
            box.addWidget(cap)
            b.setFixedHeight(77 if self.limit < 395 else 66)
            rows.addWidget(b)
            self.rows.append(b)
        self.layout_box.addLayout(rows)
        line(self.layout_box)
        controls = QHBoxLayout()
        self.pairs = combo(PAIRS, self.pair)
        self.pairs.setAccessibleName("Translation direction")
        self.langs = combo(LANGS, self.lang)
        self.langs.setAccessibleName("Speech language")

        def update():
            self.pair = self.pairs.currentData()
            self.lang = self.langs.currentData()
            self.changed.emit()

        for title, box in [("Translate", self.pairs), ("Speech", self.langs)]:
            col = QVBoxLayout()
            col.setSpacing(5)
            col.addWidget(label(title, "hint"))
            col.addWidget(box)
            box.currentIndexChanged.connect(update)
            controls.addLayout(col, 3 if box is self.pairs else 2)
        self.layout_box.addLayout(controls)
        self.fit()
        self.rows[0].setFocus()

    def message(self, title, text, busy=False):
        self.start("busy" if busy else "error", title, 436)
        msg = label(text, "hint" if busy else "warning")
        msg.setWordWrap(True)
        msg.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.layout_box.addWidget(msg)
        b = button(
            "Cancel" if busy else "Back to menu", lambda: self.action.emit("menu"), "primary"
        )
        self.layout_box.addWidget(b)
        self.fit()
        b.setFocus()

    def editor(self, placeholder, height=135):
        edit = QTextEdit()
        edit.setAcceptRichText(False)
        edit.setPlaceholderText(placeholder)
        edit.setAccessibleName(placeholder)
        edit.setFixedHeight(height)
        self.layout_box.addWidget(edit)
        return edit

    def result(self, text, png=None, translate=False, title="Extracted text"):
        self.start(
            "review",
            ("Translation" if self.limit < 420 else "Translate screen") if translate else title,
            552,
        )
        if png:
            picture = label("")
            picture.setAlignment(Qt.AlignCenter)
            pix = QPixmap()
            pix.loadFromData(png)
            picture.setPixmap(
                pix.scaled(
                    min(pix.width(), self.width() - 44),
                    min(pix.height(), 116),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )
            picture.setAccessibleName("Original region")
            self.layout_box.addWidget(picture)
        if translate:
            self.layout_box.addWidget(label(PAIRS[self.pair], "hint"))
        self.source = self.editor(
            "Original text" if png else "Transcript", 108 if translate else 186
        )
        self.source.setPlainText(text)
        actions = QHBoxLayout()
        if translate:
            self.target = self.editor("Translation", 108)
            self.target.setReadOnly(True)
            self.retry = button(
                "Translate", lambda: self.translate.emit(self.source.toPlainText())
            )
            self.retry.setEnabled(False)
            self.source.textChanged.connect(self.invalidate)
            actions.addWidget(self.retry)
            actions.addWidget(
                self.icon_button(
                    "copy", "Copy original", lambda: self.copy.emit(self.source.toPlainText())
                )
            )
        else:
            actions.addWidget(button("Save text…", self.save.emit))
        actions.addStretch()
        edit = self.target if translate else self.source
        self.primary = button(
            "Copy translation" if translate else "Copy text",
            lambda: self.copy.emit(edit.toPlainText()),
            "primary",
        )
        self.primary.setEnabled(not translate)
        actions.addWidget(self.primary)
        self.layout_box.addLayout(actions)
        self.fit()
        self.primary.setFocus()

    def invalidate(self):
        self.target.clear()
        self.retry.setEnabled(bool(self.source.toPlainText().strip()))
        self.primary.setEnabled(False)
        self.status.setText("Edited")

    def recording(self, output, source):
        self.start(
            "recording",
            ("Output" if self.limit < 420 else "Output captions") if output else "Dictate",
            504,
        )
        self.status.setText("Preparing…")
        self.device = label(source, "hint")
        self.device.setWordWrap(True)
        self.layout_box.addWidget(self.device)
        row = QHBoxLayout()
        self.clock = label("00:00", "name")
        self.bars = QProgressBar()
        self.bars.setAccessibleName("Audio level")
        self.bars.setTextVisible(False)
        self.bars.setFixedHeight(6)
        row.addWidget(self.clock)
        row.addWidget(self.bars, 1)
        self.layout_box.addLayout(row)
        self.transcript = self.editor("Waiting for speech…", 140 if output else 94)
        self.transcript.setReadOnly(True)
        self.note = label(
            "Captures all apps playing on this output."
            if output
            else "Press the shortcut again to finish.",
            "hint",
        )
        self.note.setWordWrap(True)
        self.layout_box.addWidget(self.note)
        self.finish = button("Stop and review", self.stop.emit, "primary")
        self.layout_box.addWidget(self.finish)
        self.fit()
        self.finish.setFocus()

    def append(self, text, draft=False):
        view = self.transcript
        cursor = view.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        cursor.insertText(text)
        if text and not draft:
            cursor.insertBlock()
        view.setTextCursor(cursor)
        view.ensureCursorVisible()

    def eventFilter(self, obj, event):
        if self.screen_name == "menu" and event.type() == QEvent.KeyPress and obj in self.rows:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                self.rows[
                    (self.rows.index(obj) + (1 if key == Qt.Key_Down else -1)) % len(self.rows)
                ].setFocus()
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                obj.click()
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancel.emit()
            return
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and event.modifiers() == Qt.NoModifier
            and not event.isAutoRepeat()
        ):
            focus = self.focusWidget()
            if isinstance(focus, QPushButton):
                focus.click()
                return
        if self.screen_name == "menu" and not event.isAutoRepeat():
            for action, (key, *_) in ACTIONS.items():
                if event.key() == ord(key) and event.modifiers() == Qt.NoModifier:
                    self.action.emit(action)
                    return
        if (
            self.screen_name == "review"
            and event.key() == Qt.Key_Return
            and event.modifiers() & Qt.ControlModifier
        ):
            self.primary.click()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def closeEvent(self, event):
        event.ignore()
        self.cancel.emit()
