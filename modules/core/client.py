"""A PC that joins a host."""
import re
import socket

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QTcpSocket

from modules.core.layout import Screen
from modules.core.link import BUSY, FRIEND, MOST_PCS, MOST_SCREENS, PORT, PROTOCOL, SILENCE, Link, clean
from modules.core.secure import client_context, digest, prove

INPUT = ("enter", "leave", "move", "button", "wheel", "key", "release")
PATIENCE = 6000  # milliseconds to connect


def read_layout(message):
    """The names of the PCs and all screens. Empty when it makes no sense."""
    names, screens = {}, []
    try:
        for id, name in message["pcs"][:MOST_PCS]:
            names[str(id)] = clean(name)
        for pc, id, name, width, height, primary, x, y in message["screens"][:MOST_PCS * MOST_SCREENS]:
            if pc in names and all(type(part) is int and abs(part) < 10 ** 7 for part in (width, height, x, y)) \
                    and width > 0 and height > 0:
                screens.append(Screen(pc, str(id), clean(name, "1"), 0, 0, width, height, primary is True, x, y))
    except (KeyError, TypeError, ValueError):
        return {}, []
    return names, screens


class Client(QObject):
    joined = Signal(dict)  # the host, to remember it
    failed = Signal(str)  # why it is not connected (anymore)
    layout = Signal(dict, list)
    active = Signal(object)  # the screen with the pointer: (PC, screen)
    picture = Signal(str, str, bytes)
    wanted = Signal(bool)  # whether anybody looks at the pictures of this PC
    clipboard = Signal(str)
    input = Signal(dict)

    def __init__(self, id, parent=None):
        super().__init__(parent)
        self.id, self.name = id, clean(socket.gethostname())
        self.socket = self.link = None
        self.connected = False
        self.reason = ""
        self.screens = []
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.check)

    def join(self, address, port, code="", known=None):
        """With the code, or with what is known from the last time."""
        self.stop()
        self.host = {"name": address, "address": address, "port": port, "digest": "", "key": ""}
        self.code, self.known, self.reason = code, known, "unreachable"
        opened = self.socket = QTcpSocket(self)
        opened.connected.connect(self.secure)
        opened.errorOccurred.connect(lambda _: self.fail(opened))
        opened.connectToHost(address, port)
        QTimer.singleShot(PATIENCE, opened, lambda: self.connected or self.fail(opened, True))

    def fail(self, opened, late=False):
        if opened is not self.socket or self.link and not late:
            return  # once there is a link, that says when it is over
        self.stop()
        self.failed.emit(self.reason)

    def secure(self):
        link = self.link = Link(self.socket, client_context(), False, self)
        link.most = FRIEND
        link.secure.connect(self.greet)
        link.message.connect(self.heard)
        link.closed.connect(lambda: self.gone(link))
        link.read()

    def greet(self):
        seen = digest(self.link.tls.getpeercert(True))
        if self.known and self.known["digest"] == seen:
            proof = self.known["key"]
        elif self.code:
            proof = prove(self.code, seen)
        else:
            self.reason = "stranger"  # not the host that this PC knows
            self.link.abort()
            return
        self.host.update(digest=seen, key=proof)
        self.reason = "lost"
        self.link.say({"type": "hello", "version": PROTOCOL, "proof": proof[:64], "id": self.id, "name": self.name,
                       "screens": self.describe()})

    def describe(self):
        return [[screen.id, screen.name, screen.left, screen.top, screen.width, screen.height, screen.primary]
                for screen in self.screens]

    def heard(self, message, data):
        kind = message["type"]
        if not self.connected:
            if kind == "denied":
                self.reason = message.get("reason") if isinstance(message.get("reason"), str) else "lost"
                self.link.abort()
            elif kind == "welcome":
                if message.get("proof") != self.host["key"][64:]:
                    self.reason = "stranger"  # it doesn't know the code itself, so it must not control this PC
                    self.link.abort()
                    return
                self.connected = True
                self.host["name"] = clean(message.get("name"), "host")
                self.timer.start()
                self.joined.emit(self.host)
        elif kind in INPUT:
            self.input.emit(message)
        elif kind == "ping":
            self.link.say({"type": "pong"})
        elif kind == "layout":
            self.layout.emit(*read_layout(message))
        elif kind == "active":
            self.active.emit((message.get("pc"), message.get("screen")))
        elif kind == "picture":
            self.picture.emit(str(message.get("pc")), str(message.get("screen")), data)
        elif kind == "wanted":
            self.wanted.emit(message.get("on") is True)
        elif kind == "clipboard" and isinstance(message.get("text"), str):
            self.clipboard.emit(message["text"])
        elif kind == "bye":
            self.reason = "bye"
            self.link.abort()

    def gone(self, link):
        if link is self.link:
            self.link = self.socket = None
            self.connected = False
            self.timer.stop()
            self.failed.emit(self.reason)

    def check(self):
        if self.link and self.link.quiet() > SILENCE:
            self.link.abort()

    def say(self, message, data=b""):
        if self.connected:
            self.link.say(message, data)

    def set_screens(self, screens):
        self.screens = screens
        self.say({"type": "screens", "screens": self.describe()})

    def share_picture(self, screen, picture):
        if self.connected and self.link.busy() < BUSY:
            self.say({"type": "picture", "screen": screen}, picture)

    def stop(self):
        """Without telling anybody through the signals."""
        link, opened = self.link, self.socket
        self.link = self.socket = None
        self.connected = False
        self.timer.stop()
        if link:
            link.close()
        elif opened:
            opened.abort()
            opened.deleteLater()


def read_address(text):
    """What a person types, like 192.168.1.20 or 192.168.1.20:4778: the address and the port. None when it isn't one."""
    match = re.fullmatch(r"\s*([A-Za-z0-9._-]+)(?:\s*:\s*(\d{1,5}))?\s*", text)
    if not match or match[2] and not 0 < int(match[2]) < 65536:
        return None
    return match[1], int(match[2] or PORT)
