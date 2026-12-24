"""The page to pick a host and type its code."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget)

from modules.core.client import read_address
from modules.ui.parts import Dots, Short, button, card, logo, text
from modules.ui.theme import color


class Found(QAbstractButton):
    """A host in the network."""

    def __init__(self, name, address):
        super().__init__()
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFixedHeight(54)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{name}, {address}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(0)
        for label in (Short(name, "strong"), Short(address, "name")):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            layout.addWidget(label)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        lit = self.isChecked() or self.hasFocus()
        painter.setPen(QPen(color("lit") if lit else color("card edge"), 1.6 if lit else 1))
        painter.setBrush(color("hover") if self.underMouse() or self.isChecked() else color("field"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 9, 9)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class JoinPage(QWidget):
    join = Signal(str, int, str)  # address, port, code

    def __init__(self):
        super().__init__()
        self.hosts = {}
        self.list = QVBoxLayout()
        self.list.setSpacing(8)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.addStretch()
        inside = QWidget()
        inside.setLayout(self.list)
        inside.setObjectName("plain")
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(inside)
        area.setStyleSheet("QScrollArea, QWidget#plain { background: transparent; }")
        self.empty = text("Open SimpleDisplay on the PC with the\nmouse and keyboard, and choose Host.", "name")
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(text("Hosts in your network", "part"))
        left.addWidget(self.empty)
        left.addWidget(area, 1)

        self.address = QLineEdit()
        self.address.setPlaceholderText("192.168.1.20")
        self.address.setAccessibleName("Address of the host")
        self.address.setMaxLength(80)
        self.code = QLineEdit()
        self.code.setPlaceholderText("123 456")
        self.code.setAccessibleName("Code of the host")
        self.code.setMaxLength(7)
        self.connect_button = button("Connect", name="main")
        self.connect_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        right = QGridLayout()
        right.setVerticalSpacing(6)
        right.addWidget(text("Connect", "part"), 0, 0)
        right.addWidget(text("Pick a host or type its address.\nThe address and the code are shown there.", "name"), 1, 0)
        right.setRowMinimumHeight(2, 6)
        right.addWidget(text("Address", "name"), 3, 0)
        right.addWidget(self.address, 4, 0)
        right.setRowMinimumHeight(5, 4)
        right.addWidget(text("Code", "name"), 6, 0)
        right.addWidget(self.code, 7, 0)
        right.setRowMinimumHeight(8, 10)
        right.addWidget(self.connect_button, 9, 0, Qt.AlignLeft)
        right.setRowStretch(10, 1)

        box = card()
        box.setFixedSize(700, 330)
        row = QHBoxLayout(box)
        row.setContentsMargins(28, 26, 28, 26)
        row.setSpacing(32)
        row.addLayout(left, 1)
        row.addLayout(right, 1)
        title = text("Join a host", "title")
        title.setAlignment(Qt.AlignCenter)
        self.dots = Dots()
        self.status = text("", "name")
        waiting = QHBoxLayout()
        waiting.addStretch()
        waiting.addWidget(self.dots)
        waiting.addWidget(self.status)
        waiting.addStretch()
        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(logo())
        layout.addSpacing(10)
        layout.addWidget(title)
        layout.addSpacing(18)
        layout.addWidget(box, 0, Qt.AlignHCenter)
        layout.addSpacing(18)
        layout.addLayout(waiting)
        layout.addStretch()

        self.address.textEdited.connect(self.typed)
        self.address.textChanged.connect(self.check)
        self.code.textChanged.connect(self.check)
        self.address.returnPressed.connect(self.code.setFocus)
        self.code.returnPressed.connect(self.go)
        self.connect_button.clicked.connect(self.go)
        self.check()

    def apply_theme(self):
        self.update()

    def set_status(self, words, waiting=True):
        self.status.setText(words)
        self.dots.setVisible(waiting)

    def digits(self):
        return "".join(char for char in self.code.text() if char in "0123456789")

    def check(self):
        self.connect_button.setEnabled(bool(read_address(self.address.text())) and len(self.digits()) == 6)

    def go(self):
        if self.connect_button.isEnabled():
            self.join.emit(*read_address(self.address.text()), self.digits())

    def typed(self):
        """An address by hand: no host of the list is picked anymore."""
        for row in self.hosts.values():
            row.setAutoExclusive(False)
            row.setChecked(row.address == self.address.text())
            row.setAutoExclusive(True)

    def pick(self, address):
        self.address.setText(address)
        self.code.setFocus()
        self.code.selectAll()

    def show_hosts(self, found):
        picked = self.address.text()
        for row in self.hosts.values():
            self.list.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.hosts = {}
        for digest, (name, address, port) in sorted(found.items(), key=lambda item: item[1]):
            row = Found(name, address)
            row.address = f"{address}:{port}"
            row.clicked.connect(lambda _=False, address=row.address: self.pick(address))
            row.setChecked(row.address == picked)
            self.hosts[digest] = row
            self.list.insertWidget(self.list.count() - 1, row)
        self.empty.setVisible(not found)
        if len(found) == 1 and not picked:  # nothing to choose
            next(iter(self.hosts.values())).click()
