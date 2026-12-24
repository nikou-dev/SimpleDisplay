"""Copied text, to share it with the other PCs."""
from PySide6.QtCore import QMimeData, QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

MOST = 1024 * 1024  # characters
# Password managers mark what they copy with these. It stays on its own PC.
SECRET = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")
HISTORY = "CanIncludeInClipboardHistory"  # secret when it says 0


def windows_format(name):
    return f'application/x-qt-windows-mime;value="{name}"'


def shareable(data):
    if data is None or not data.hasText() or data.hasUrls():
        return ""
    if any(data.hasFormat(windows_format(name)) for name in SECRET):
        return ""
    if data.hasFormat(windows_format(HISTORY)) and not any(bytes(data.data(windows_format(HISTORY)).data())):
        return ""
    text = data.text()
    return text if len(text) <= MOST else ""


class Clipboard(QObject):
    copied = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.on = True
        self.last = ""  # so that text from another PC doesn't go back there
        self.board = QGuiApplication.clipboard()
        self.timer = QTimer(self, singleShot=True, interval=60)  # some programs copy in several steps
        self.timer.timeout.connect(self.look)
        self.board.dataChanged.connect(self.timer.start)

    def look(self):
        text = shareable(self.board.mimeData()) if self.on else ""
        if text != self.last:
            self.last = text
            if text:
                self.copied.emit(text)

    def put(self, text):
        if self.on and isinstance(text, str) and 0 < len(text) <= MOST and text != self.last:
            self.last = text
            data = QMimeData()
            data.setText(text)
            self.board.setMimeData(data)
