"""App-wide log: call log(source, text, kind) anywhere in the UI thread, LogPage shows every line with its time."""
from html import escape

from PySide6.QtCore import QObject, QTime, Signal
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QVBoxLayout, QWidget

# mid tones, readable on both themes; "info" keeps the theme's text color
COLORS = {"info": "", "ok": "color:#2fa866", "error": "color:#e5484d"}


class _Log(QObject):
    added = Signal(str, str, str)


_log = _Log()


def log(source, text, kind="info"):
    _log.added.emit(source, text, kind)


class LogPage(QWidget):
    def __init__(self):
        super().__init__()
        self.text = QPlainTextEdit(objectName="log", readOnly=True)
        self.text.setMaximumBlockCount(20000)  # shortcut: oldest lines drop out, write a file if history must survive
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(18)
        lay.addWidget(QLabel("Log", objectName="title"))
        lay.addWidget(self.text, 1)
        _log.added.connect(self._add)

    def _add(self, source, text, kind):
        now = QTime.currentTime().toString("HH:mm:ss.zzz")
        self.text.appendHtml(f'<span style="color:#7d8496">{now}</span>&nbsp; '
                             f'<span style="color:#9474f5">{source}</span>&nbsp; '
                             f'<span style="{COLORS[kind]}">{escape(text)}</span>')
