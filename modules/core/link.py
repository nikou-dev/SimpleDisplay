"""One connection between two PCs. What they say to each other is in PROTOCOL.md."""
import json
import ssl
import struct
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QAbstractSocket, QHostAddress

PORT = 4777
PROTOCOL = 1
LISTEN = QHostAddress.AnyIPv4
MOST_PCS = 10  # with the host
MOST_SCREENS = 16  # of one PC
SILENCE = 8  # seconds until a quiet PC counts as gone
STRANGER, FRIEND = 4 * 1024, 4 * 1024 * 1024  # the most bytes in a message, before and after the code is right
BUSY = 512 * 1024  # with this much still waiting to go out, pictures are left out
STUCK = 16 * 1024 * 1024
HEAD = struct.Struct("!II")


class Link(QObject):
    """Python does the encryption, Qt moves the bytes. (Qt can encrypt too, but with the encryption of Windows
    one in ten connections failed.)
    """
    secure = Signal()
    message = Signal(dict, bytes)
    closed = Signal()

    def __init__(self, socket, context, server, parent=None):
        super().__init__(parent)
        self.socket = socket
        socket.setParent(self)
        socket.setSocketOption(QAbstractSocket.LowDelayOption, 1)  # moves of the pointer must not wait for more
        self.most = STRANGER
        self.buffer = bytearray()
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.tls = context.wrap_bio(self.incoming, self.outgoing, server_side=server)
        self.is_secure = False
        self.open = True
        self.seen = time.monotonic()
        socket.readyRead.connect(self.read)
        socket.disconnected.connect(self.end)

    def quiet(self):
        return time.monotonic() - self.seen

    def busy(self):
        return self.socket.bytesToWrite()

    def say(self, message, data=b""):
        if not self.open or not self.is_secure:
            return
        if self.busy() > STUCK:
            self.abort()
            return
        text = json.dumps(message).encode()
        self.tls.write(HEAD.pack(len(text), len(data)) + text + data)
        self.send()

    def send(self):
        if self.outgoing.pending:
            self.socket.write(self.outgoing.read())

    def read(self):
        """Also starts the encryption, so a client calls it once by itself."""
        if not self.open:
            return
        self.incoming.write(self.socket.readAll().data())
        try:
            if not self.is_secure:
                self.tls.do_handshake()
                self.is_secure = True
                self.send()
                self.secure.emit()
            while self.open and (part := self.tls.read(256 * 1024)):
                self.buffer += part
                self.take_messages()
        except ssl.SSLWantReadError:
            pass
        except ssl.SSLError:
            self.abort()
        if self.open:
            self.send()

    def take_messages(self):
        while self.open and len(self.buffer) >= HEAD.size:
            text, data = HEAD.unpack_from(self.buffer)
            if text + data > self.most:
                self.abort()
                return
            end = HEAD.size + text + data
            if len(self.buffer) < end:
                return
            raw, blob = bytes(self.buffer[HEAD.size:HEAD.size + text]), bytes(self.buffer[HEAD.size + text:end])
            del self.buffer[:end]
            self.seen = time.monotonic()
            try:
                message = json.loads(raw)
            except (ValueError, RecursionError):
                message = None
            if not isinstance(message, dict) or not isinstance(message.get("type"), str):
                self.abort()
                return
            self.message.emit(message, blob)

    def close(self):
        """Sends what was said before, then hangs up."""
        if self.open:
            self.socket.disconnectFromHost()
            QTimer.singleShot(2000, self, self.abort)  # when the other side doesn't answer

    def abort(self):
        self.socket.abort()
        self.end()

    def end(self):
        if self.open:
            self.open = False
            self.closed.emit()
            self.deleteLater()


def clean(name, fallback="PC"):
    """A name from another PC, safe to show."""
    text = "".join(char if char.isprintable() else " " for char in name) if isinstance(name, str) else ""
    return " ".join(text.split())[:40] or fallback
