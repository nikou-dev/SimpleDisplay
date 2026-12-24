"""The page with the screens, for the host and for the PCs that joined it."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from modules.core.discovery import addresses
from modules.core.link import MOST_PCS
from modules.ui.parts import Short, SpeedSlider, Spot, button, card, line, text
from modules.ui.screenmap import ScreenMap
from modules.ui.theme import icon, pc_color


class BoardPage(QWidget):
    renew = Signal()
    line_up = Signal()
    disconnect_pc = Signal(str)
    speed = Signal(str, int)  # PC, tenths

    def __init__(self, own_id, port=None, code="", speeds=None):
        """With a code it is the page of the host."""
        super().__init__()
        self.own_id, self.port, self.hosting = own_id, port, bool(code)
        self.speeds = speeds or {}
        self.map = ScreenMap(self.hosting)
        side = card()
        side.setFixedWidth(258)
        inside = QVBoxLayout(side)
        inside.setContentsMargins(18, 16, 14, 14)
        inside.setSpacing(6)
        if self.hosting:
            self.make_code(inside, code)

        self.title = text("PCs", "part")
        self.count = text("", "name")
        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.count)
        inside.addLayout(head)
        self.rows = QVBoxLayout()
        self.rows.setContentsMargins(0, 2, 4, 0)
        self.rows.setSpacing(2)
        self.rows.addStretch()
        plain = QWidget()
        plain.setObjectName("plain")
        plain.setLayout(self.rows)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(plain)
        area.setStyleSheet("QScrollArea, QWidget#plain { background: transparent; }")
        inside.addWidget(area, 1)
        self.tidy = None
        if self.hosting:
            self.tidy = button("  Line up screens", "Put all PCs next to each other again")
            self.tidy.clicked.connect(self.line_up)
            inside.addWidget(self.tidy)
        self.shown = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 2)
        layout.setSpacing(12)
        layout.addWidget(self.map, 1)
        layout.addWidget(side)

    def make_code(self, inside, code):
        inside.addWidget(text("Connect a PC", "part"))
        about = text("Choose Join in SimpleDisplay on the other PC, pick this one and type the code.", "name")
        about.setWordWrap(True)
        inside.addWidget(about)
        inside.addSpacing(6)
        self.address, self.code = text("", "strong"), text("", "value")
        for value in (self.address, self.code):
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.renew_button = button(tip="New code\nPCs that connected before have to type it again", name="small")
        self.renew_button.clicked.connect(self.renew)
        values = QGridLayout()
        values.setVerticalSpacing(1)
        values.addWidget(text("Code", "name"), 0, 0)
        values.addWidget(self.code, 1, 0)
        values.addWidget(self.renew_button, 1, 1, Qt.AlignRight)
        values.setRowMinimumHeight(2, 6)
        values.addWidget(text("Address", "name"), 3, 0)
        values.addWidget(self.address, 4, 0, 1, 2)
        inside.addLayout(values)
        inside.addSpacing(10)
        inside.addWidget(line())
        inside.addSpacing(8)
        self.set_code(code)
        self.timer = QTimer(self, interval=4000)  # the network can change while this is open
        self.timer.timeout.connect(self.show_address)
        self.timer.start()
        self.show_address()

    def set_code(self, code):
        self.code.setText(f"{code[:3]} {code[3:]}")

    def show_address(self):
        hosts = addresses()
        self.address.setText(f"{hosts[0]}:{self.port}" if hosts and self.port else "No network")
        self.address.setToolTip("Other addresses of this PC: " + ", ".join(hosts[1:]) if hosts[1:] else "")

    def show_layout(self, names, screens):
        self.map.show_layout(names, screens)
        self.count.setText(f"{len(names)} of {MOST_PCS}")
        shown = [(pc, name, sum(screen.pc == pc for screen in screens)) for pc, name in names.items()]
        if shown == self.shown:
            return
        self.shown = shown
        while self.rows.count() > 1:
            row = self.rows.takeAt(0).widget()
            row.hide()
            row.deleteLater()
        for number, (pc, name, count) in enumerate(shown):
            self.rows.insertWidget(number, self.make_row(number, pc, name, count))

    def make_row(self, number, pc, name, count):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 5, 0, 5)
        layout.setSpacing(10)
        layout.addWidget(Spot(pc_color(number)))
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addWidget(Short(name, "strong"))
        about = "1 screen" if count == 1 else f"{count} screens"
        what = ["Host"] if number == 0 else []
        if pc == self.own_id:
            what.append("this PC")
        words.addWidget(Short(" · ".join([*what, about]), "name"))
        layout.addLayout(words, 1)
        if self.hosting and pc != self.own_id:
            remove = button(tip=f"Disconnect {name}", name="small")
            remove.setIcon(icon("disconnect"))
            remove.clicked.connect(lambda: self.disconnect_pc.emit(pc))
            layout.addWidget(remove)
            words.addLayout(self.make_speed(pc, name))
        return row

    def make_speed(self, pc, name):
        slider = SpeedSlider(self.speeds.get(pc, 10), name)
        value = text(f"{slider.value() / 10:.1f}×", "name")
        value.setFixedWidth(30)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def change(speed):
            self.speeds[pc] = speed
            value.setText(f"{speed / 10:.1f}×")
            self.speed.emit(pc, speed)
        slider.valueChanged.connect(change)
        result = QHBoxLayout()
        result.setSpacing(6)
        result.addWidget(slider, 1)
        result.addWidget(value)
        return result

    def apply_theme(self):
        if self.hosting:
            self.renew_button.setIcon(icon("refresh"))
            self.tidy.setIcon(icon("lineup"))
        for remove in self.findChildren(type(button()), "small"):
            if remove.toolTip().startswith("Disconnect "):
                remove.setIcon(icon("disconnect"))
        self.map.update()
