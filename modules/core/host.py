"""The host: lets the other PCs in and passes on what they share."""
import re
import secrets
import socket
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer

from modules.core import link as network
from modules.core.layout import Screen
from modules.core.link import BUSY, FRIEND, MOST_PCS, MOST_SCREENS, PORT, PROTOCOL, SILENCE, Link, clean
from modules.core.secure import prove

WRONG_CODES, PAUSE = 5, 30  # after this many wrong codes, nobody gets in for this many seconds
FROZEN = 3  # seconds until a quiet PC loses the pointer
BIGGEST = 32768  # pixels


@dataclass
class Pc:
    link: Link
    id: str
    name: str
    screens: list = field(default_factory=list)
    looking: bool = False  # whether it shows the pictures


def read_screens(pc, message):
    """The screens another PC says it has, without the ones that make no sense."""
    found = {}
    entries = message.get("screens")
    for entry in entries[:MOST_SCREENS] if isinstance(entries, list) else []:
        if not (isinstance(entry, list) and len(entry) == 7 and all(isinstance(part, str) for part in entry[:2])
                and all(type(part) is int for part in entry[2:6])):
            continue
        id, name, left, top, width, height, primary = entry
        if id and len(id) <= 64 and 0 < width <= BIGGEST and 0 < height <= BIGGEST \
                and abs(left) <= BIGGEST * 2 and abs(top) <= BIGGEST * 2:
            found[id] = Screen(pc, id, clean(name, "1")[:8], left, top, width, height, primary is True)
    return list(found.values())


class Host(QObject):
    changed = Signal()  # other PCs or other screens
    left = Signal(str)  # name of a PC that is gone without asking
    frozen = Signal(str)  # id
    picture = Signal(str, str, bytes)  # PC, screen, JPEG
    looking = Signal()
    clipboard = Signal(str)

    def __init__(self, identity, id, code, parent=None):
        super().__init__(parent)
        self.identity, self.id, self.name = identity, id, clean(socket.gethostname())
        self.pcs = {}
        self.pictures = {}  # the last one of each screen, for who comes later
        self.wrong = self.closed_until = 0
        self.set_code(code)
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self.welcome)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.check)

    def listen(self, port=PORT):
        """The usual port, or another one when that is taken. 0 when nothing works."""
        for port in (*range(port, port + 5), 0) if port else (0,):
            if self.server.listen(QHostAddress(network.LISTEN), port):
                self.timer.start()
                return self.server.serverPort()
        return 0

    def set_code(self, code):
        proof = prove(code, self.identity.digest)
        self.expected, self.answer = proof[:64], proof[64:]

    # Letting PCs in

    def welcome(self):
        while self.server.hasPendingConnections():
            link = Link(self.server.nextPendingConnection(), self.identity.context, True, self)
            link.pc = None
            link.message.connect(lambda message, data, link=link: self.heard(link, message, data))
            link.closed.connect(lambda link=link: self.gone(link))
            QTimer.singleShot(8000, link, lambda link=link: link.pc or link.abort())
            link.read()  # what came before this was connected

    def heard(self, link, message, data):
        kind = message["type"]
        if not link.pc:
            if kind == "hello":
                self.check_hello(link, message)
            return
        pc = link.pc
        if kind == "screens":
            pc.screens = read_screens(pc.id, message)
            self.changed.emit()
        elif kind == "looking":
            pc.looking = message.get("on") is True
            if pc.looking:
                for (owner, screen), picture in self.pictures.items():
                    self.say_picture(pc, owner, screen, picture)
            self.looking.emit()
        elif kind == "picture":
            screen = message.get("screen")
            if any(own.id == screen for own in pc.screens):
                self.picture.emit(pc.id, screen, data)
        elif kind == "clipboard" and isinstance(message.get("text"), str):
            self.share_text(message["text"], pc.id)
            self.clipboard.emit(message["text"])

    def check_hello(self, link, message):
        id, reason = message.get("id"), ""
        if time.monotonic() < self.closed_until:
            reason = "wait"
        elif message.get("version") != PROTOCOL:
            reason = "version"
        elif not secrets.compare_digest(str(message.get("proof")).encode(), self.expected.encode()):
            reason = "code"
            self.wrong += 1
            if self.wrong >= WRONG_CODES:
                self.wrong, self.closed_until = 0, time.monotonic() + PAUSE
        elif not isinstance(id, str) or not re.fullmatch(r"[0-9a-f]{32}", id) or id == self.id:
            reason = "self"
        elif id not in self.pcs and len(self.pcs) + 1 >= MOST_PCS:
            reason = "full"
        if reason:
            link.say({"type": "denied", "reason": reason})
            link.close()
            return
        self.wrong = 0
        if id in self.pcs:  # the same one coming back before the old connection is over
            old = self.pcs.pop(id)
            old.link.pc = None
            old.link.abort()
        link.most = FRIEND
        link.pc = self.pcs[id] = Pc(link, id, clean(message.get("name")), read_screens(id, message))
        link.say({"type": "welcome", "proof": self.answer, "name": self.name})
        self.changed.emit()

    def gone(self, link):
        if link.pc and self.pcs.get(link.pc.id) is link.pc:
            self.remove(link.pc.id)
            self.left.emit(link.pc.name)

    def remove(self, id):
        self.pcs.pop(id)
        self.pictures = {key: picture for key, picture in self.pictures.items() if key[0] != id}
        self.changed.emit()
        self.looking.emit()

    def disconnect_pc(self, id):
        """On purpose, so that PC should not come back by itself."""
        pc = self.pcs.get(id)
        if pc:
            pc.link.pc = None
            pc.link.say({"type": "bye"})
            pc.link.close()
            self.remove(id)

    def check(self):
        for pc in list(self.pcs.values()):
            quiet = pc.link.quiet()
            if quiet > SILENCE:
                pc.link.abort()
                continue
            if quiet > FROZEN:
                self.frozen.emit(pc.id)
            pc.link.say({"type": "ping"})

    # Telling them things

    def say(self, id, message):
        if id in self.pcs:
            self.pcs[id].link.say(message)

    def say_all(self, message, but=None):
        for pc in list(self.pcs.values()):
            if pc.id != but:
                pc.link.say(message)

    def share_text(self, text, source=None):
        self.say_all({"type": "clipboard", "text": text}, source)

    def share_picture(self, owner, screen, picture):
        self.pictures[owner, screen] = picture
        for pc in list(self.pcs.values()):
            self.say_picture(pc, owner, screen, picture)

    @staticmethod
    def say_picture(pc, owner, screen, picture):
        if pc.looking and pc.id != owner and pc.link.busy() < BUSY:
            pc.link.say({"type": "picture", "pc": owner, "screen": screen}, picture)

    def close(self):
        """Without a goodbye: the other PCs come back when the host does."""
        self.timer.stop()
        self.server.close()
        pcs, self.pcs = self.pcs, {}
        for pc in pcs.values():
            pc.link.close()
