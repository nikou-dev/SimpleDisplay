"""The first page: what this PC is going to be."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from modules.ui.parts import logo, text
from modules.ui.theme import color, icon


class Choice(QAbstractButton):
    """A big button with a picture, a title and what it means."""

    def __init__(self, picture, title, words):
        super().__init__()
        self.picture = picture
        self.tabbed = False  # reached with the Tab key
        self.setFixedSize(300, 210)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(words)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        name, about = text(title, "title"), text(words, "name")
        about.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(8)
        for label in (self.image, name, about):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
        layout.addStretch()

    def apply_theme(self):
        self.image.setPixmap(icon(self.picture).pixmap(QSize(56, 56), self.devicePixelRatioF()))

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        lit = self.underMouse() or self.tabbed
        painter.setPen(QPen(color("lit") if lit else color("card edge"), 1.6 if lit else 1))
        painter.setBrush(color("hover") if self.isDown() else color("card"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 14, 14)

    def focusInEvent(self, event):
        self.tabbed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.tabbed = False
        super().focusOutEvent(event)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class StartPage(QWidget):
    host = Signal()
    join = Signal()

    def __init__(self):
        super().__init__()
        self.choices = (Choice("host", "Host", "Share the mouse and keyboard of this PC with the others"),
                        Choice("join", "Join", "Let the mouse and keyboard of another PC come to this one"))
        self.choices[0].clicked.connect(self.host)
        self.choices[1].clicked.connect(self.join)
        row = QHBoxLayout()
        row.setSpacing(18)
        row.addStretch()
        for choice in self.choices:
            row.addWidget(choice)
        row.addStretch()
        title = text("One mouse and keyboard for up to 10 PCs", "title")
        title.setAlignment(Qt.AlignCenter)
        about = text("Host on the PC with the mouse and keyboard you want to use. Join on the others.", "name")
        about.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(logo())
        layout.addSpacing(16)
        layout.addWidget(title)
        layout.addSpacing(4)
        layout.addWidget(about)
        layout.addSpacing(26)
        layout.addLayout(row)
        layout.addStretch()

    def apply_theme(self):
        for choice in self.choices:
            choice.apply_theme()
