"""Finds the hosts in the network: a client asks everybody, and each host answers."""
import json
import socket
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QAbstractSocket, QHostAddress, QNetworkInterface, QUdpSocket

from modules.core import link as network
from modules.core.link import PORT, PROTOCOL, clean

QUESTION = b"SimpleDisplay: who is a host?"
FORGET = 7  # seconds after the last answer
VIRTUAL = ("vethernet", "virtualbox", "vmware", "wsl", "hyper-v", "docker", "loopback")


def networks():
    """(name, address, broadcast address) of this PC in each network."""
    for interface in QNetworkInterface.allInterfaces():
        flags = interface.flags()
        if not flags & QNetworkInterface.IsRunning or flags & QNetworkInterface.IsLoopBack:
            continue
        for entry in interface.addressEntries():
            if entry.ip().protocol() == QAbstractSocket.IPv4Protocol:
                yield interface.humanReadableName().lower(), entry.ip().toString(), entry.broadcast()


def addresses():
    """The addresses of this PC, the most likely one first."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 53))  # sends nothing, only picks the network that would be used
            main = probe.getsockname()[0]
    except OSError:
        main = ""
    found = [(text != main, any(word in name for word in VIRTUAL), text) for name, text, _ in networks()
             if not text.startswith("169.254.")]
    return [text for _, _, text in sorted(found)][:4]


class Answerer(QObject):
    """On the host."""

    def __init__(self, name, port, digest, parent=None):
        super().__init__(parent)
        self.answer = json.dumps({"app": "SimpleDisplay", "version": PROTOCOL, "name": name, "port": port,
                                  "digest": digest}).encode()
        self.socket = QUdpSocket(self)
        self.socket.readyRead.connect(self.read)
        self.socket.bind(QHostAddress(network.LISTEN), PORT)

    def read(self):
        while self.socket.hasPendingDatagrams():
            datagram = self.socket.receiveDatagram()
            if bytes(datagram.data().data()) == QUESTION:
                self.socket.writeDatagram(self.answer, datagram.senderAddress(), datagram.senderPort())

    def close(self):
        self.socket.close()


class Finder(QObject):
    """On the client. found has {digest: (name, address, port)}."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.found, self.seen = {}, {}
        self.socket = QUdpSocket(self)
        self.socket.readyRead.connect(self.read)
        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.ask)

    def start(self):
        if not self.timer.isActive():
            self.socket.bind(QHostAddress(QHostAddress.AnyIPv4), 0)
            self.timer.start()
            self.ask()

    def stop(self):
        self.timer.stop()
        self.socket.close()
        self.found, self.seen = {}, {}

    def ask(self):
        everybody = {broadcast.toString() for _, _, broadcast in networks() if not broadcast.isNull()}
        for address in {"255.255.255.255", *everybody}:
            self.socket.writeDatagram(QUESTION, QHostAddress(address), PORT)
        now = time.monotonic()
        old = [digest for digest, seen in self.seen.items() if now - seen > FORGET]
        for digest in old:
            del self.found[digest], self.seen[digest]
        if old:
            self.changed.emit()

    def read(self):
        while self.socket.hasPendingDatagrams():
            datagram = self.socket.receiveDatagram()
            try:
                answer = json.loads(bytes(datagram.data().data()))
                digest, port = answer["digest"], answer["port"]
                fine = (answer["app"] == "SimpleDisplay" and type(digest) is str and len(digest) == 64
                        and type(port) is int and 0 < port < 65536)
            except (ValueError, TypeError, KeyError, RecursionError):
                continue
            if not fine or digest not in self.found and len(self.found) >= 20:
                continue
            address = QHostAddress(datagram.senderAddress().toIPv4Address()).toString()
            # A host in two networks answers twice. The first way that works stays.
            fresh = self.found.get(digest) or (clean(answer.get("name")), address, port)
            if fresh[1] == address:
                fresh = clean(answer.get("name")), address, port
            self.seen[digest] = time.monotonic()
            if self.found.get(digest) != fresh:
                self.found[digest] = fresh
                self.changed.emit()
