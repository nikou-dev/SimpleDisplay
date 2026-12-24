"""For the tests with windows: replaces the screens, the mouse, the keyboard and the clipboard of this PC."""
import faulthandler
import os
import sys
import tempfile
import time
from pathlib import Path

faulthandler.enable()
HOME = Path(tempfile.mkdtemp())
os.environ["LOCALAPPDATA"] = str(HOME)
SHOTS = sys.argv[1] if len(sys.argv) > 1 else ""

from PySide6.QtCore import QBuffer, QIODevice, QObject, QRect, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtNetwork import QHostAddress  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from modules.core import discovery, link, monitors, session  # noqa: E402
from modules.core.hands import Hands  # noqa: E402
from modules.core.layout import Screen  # noqa: E402
from modules.core.session import Hosting, Joining  # noqa: E402
from modules.ui.window import Window  # noqa: E402

app = QApplication(sys.argv[:1])
real_monitors, real_picture = monitors.monitors, monitors.take_picture
failed = 0


def wait(until, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if until():
            return True
        time.sleep(0.003)
    return False


def pause(seconds):
    wait(lambda: False, seconds)


def check(name, fine):
    global failed
    print("ok  " if fine else "FAIL", name, flush=True)
    failed += not fine


def shot(name, widget):
    if SHOTS:
        pause(0.35)
        widget.grab().save(f"{SHOTS}/{name}.png")


# What replaces this PC

def fake_picture(screen):
    """A desktop that is made up."""
    image = QImage(480, round(480 * screen.height / screen.width), QImage.Format_RGB32)
    painter = QPainter(image)
    hue = hash_of(screen.pc + screen.id)
    sky = QLinearGradient(0, 0, image.width(), image.height())
    sky.setColorAt(0, QColor.fromHsv(hue, 150, 170))
    sky.setColorAt(1, QColor.fromHsv((hue + 60) % 360, 190, 60))
    painter.fillRect(image.rect(), sky)
    painter.fillRect(QRect(70, 40, 250, 150), QColor("#f4f4f8"))
    painter.fillRect(QRect(70, 40, 250, 16), QColor("#d5d5de"))
    painter.fillRect(0, image.height() - 16, image.width(), 16, QColor(20, 20, 26))
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPG", 80)
    return bytes(buffer.data().data())


def hash_of(text):
    return sum(ord(char) * (i + 7) * 31 for i, char in enumerate(text)) % 360


class Copied(QObject):
    copied = Signal(str)


class FakeBoard(Copied):
    def __init__(self):
        super().__init__()
        self.on, self.got = True, []

    def put(self, text):
        self.got.append(text)


class FakeHooks:
    def __init__(self, pointer):
        self.pointer = pointer

    def start(self):
        return True

    def stop(self):
        pass


class FakeWindows:
    parked = -500, -500

    def __init__(self):
        self.puts = []

    def put(self, x, y):
        self.puts.append((x, y))

    def park(self):
        pass

    def is_confined(self):
        return False


HOST_SCREENS = (("1", 0, 0, 2560, 1440, True), ("2", 2560, 180, 1920, 1080, False))
CLIENT_SCREENS = (("1", 0, 0, 1920, 1080, True),)
wanted = {}


def fake_monitors(pc):
    return [Screen(pc, f"D{name}", name, *rest) for name, *rest in wanted.get(pc, CLIENT_SCREENS)]


session.monitors = fake_monitors
monitors.take_picture = fake_picture
session.is_locked = lambda: False
session.cursor = lambda: (700, 600)
session.is_button_down = lambda: False
link.LISTEN = QHostAddress.LocalHost
discovery.PORT = 20000 + os.getpid() % 40000  # so tests at the same time do not find each other
discovery.networks = lambda: [("test", "127.0.0.1", QHostAddress("127.0.0.1"))]
QWidget.show_quietly = lambda self: (self.setAttribute(Qt.WA_ShowWithoutActivating), self.show())

# A host and a client, each with their window

sent = []  # what would reach Windows on the client


def make_board(parent):
    return FakeBoard()


session.Clipboard = make_board


def start_host(options, port=0):
    window = Window(options, lambda options, parent: Hosting(options, parent, port, FakeHooks, FakeWindows()))
    window.show_quietly()
    return window


def finish():
    print("FAILED:" if failed else "All fine.", failed or "", flush=True)
    sys.stdout.flush()
    sys.exit(bool(failed))


def make_joining(options, parent):
    result = Joining(options, parent, Hands())
    result.hands.send = sent.extend
    return result
