"""How things look that are on more than one page."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QSlider, QToolButton, QWidget

from modules.core.options import SPEEDS
from modules.ui.theme import ICONS

ICON = ICONS.parent / "icon.ico"
STYLE = """
QLabel { color: {icon}; }
QLabel#title { font-size: 22px; font-weight: 600; }
QLabel#part { font-size: 15px; font-weight: 600; }
QLabel#name, QLabel#about { color: {faint text}; }
QLabel#value { font-size: 17px; font-weight: 600; }
QLabel#strong { font-weight: 600; }
QLabel#good { color: {good}; }
QFrame#card { background: {card}; border: 1px solid {card edge}; border-radius: 14px; }
QFrame#line { background: {card edge}; border: none; }
QToolButton { border: none; border-radius: 6px; padding: 7px; }
QToolButton:hover { background: {hover}; }
QToolButton:pressed { background: {pressed}; }
QToolButton#small { padding: 4px; }
QToolButton#text { background: {button}; color: {icon}; padding: 7px 12px; }
QToolButton#text:hover { background: {hover}; }
QToolButton#text:pressed { background: {pressed}; }
QFrame#card QToolButton#text { background: {hover}; }
QFrame#card QToolButton#text:hover { background: {pressed}; }
QToolButton#main { background: {lit}; color: {lit text}; border-radius: 8px; padding: 10px 18px; font-weight: 600; }
QToolButton#main:hover { background: {lit hover}; }
QToolButton#main:disabled { background: {hover}; color: {dim}; }
QSlider { height: 18px; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: {pressed}; }
QSlider::sub-page:horizontal { height: 4px; border-radius: 2px; background: {faint text}; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; border-radius: 6px; background: {icon}; }
QLineEdit { background: {field}; color: {icon}; border: 1px solid {card edge}; border-radius: 8px; padding: 8px 10px;
            font-size: 14px; }
QLineEdit:focus { border-color: {accent}; }
"""


def text(words="", name=""):
    label = QLabel(words)
    label.setObjectName(name)
    label.setTextFormat(Qt.PlainText)  # names come from other PCs
    return label


def line():
    result = QFrame()
    result.setObjectName("line")
    result.setFixedHeight(1)
    return result


def card():
    result = QFrame()
    result.setObjectName("card")
    return result


def button(words="", tip="", name="", size=18):
    """With words, or only an icon and a tip that says what it does."""
    result = QToolButton()
    result.setObjectName(name or ("text" if words else ""))
    result.setIconSize(QSize(size, size))
    result.setText(words)
    result.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if words else Qt.ToolButtonIconOnly)
    result.setToolTip(tip)
    result.setAccessibleName(words.strip() or tip.split("\n")[0])
    result.setFocusPolicy(Qt.TabFocus)
    return result


def logo(size=64):
    label = QLabel()
    label.setPixmap(QIcon(str(ICON)).pixmap(QSize(size, size), label.devicePixelRatioF()))
    label.setAlignment(Qt.AlignCenter)
    return label


class Short(QLabel):
    """Text that ends in ... when there is no room for it."""

    def __init__(self, words="", name=""):
        super().__init__()
        self.setObjectName(name)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.full = words
        self.setText(words)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(QFontMetrics(self.font()).elidedText(self.full, Qt.ElideRight, self.width()))


class SpeedSlider(QSlider):
    def __init__(self, speed, name):
        super().__init__(Qt.Horizontal)
        self.setRange(*SPEEDS)
        self.setValue(speed)
        self.setPageStep(1)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"Pointer speed on {name}")
        self.setToolTip(f"Pointer speed on {name}\nDouble-click for normal")

    def mouseDoubleClickEvent(self, _):
        self.setValue(10)

    def wheelEvent(self, event):
        event.ignore()  # scrolling the list must not change it


class Spot(QWidget):
    """A dot in the color of a PC."""

    def __init__(self, color):
        super().__init__()
        self.color = color
        self.setFixedSize(12, 12)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.color)
        painter.drawEllipse(1, 1, 10, 10)


class Dots(QWidget):
    """Shows that the app is waiting."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(30, 10)
        self.step = 0
        self.timer = QTimer(self, interval=400)
        self.timer.timeout.connect(self.next)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def next(self):
        self.step = (self.step + 1) % 3
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        for i in range(3):
            color = QColor("#ffc21a")
            color.setAlphaF(1 if i == self.step else 0.3)
            painter.setBrush(color)
            painter.drawEllipse(2 + i * 10, 2, 6, 6)
