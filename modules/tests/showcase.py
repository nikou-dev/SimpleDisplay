"""python -m modules.tests.showcase

Makes docs/showcase.gif from the real window of a host, with PCs that are made up. Needs ffmpeg.
"""
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QMouseEvent, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication

from modules.tests.fakes import HOME, app, pause, start_host, wait, wanted
from modules.core import monitors
from modules.core.client import Client
from modules.core.layout import Screen
from modules.core.options import Options
from modules.ui import board
from modules.ui.parts import SpeedSlider
from modules.ui.screenmap import ARROW
from modules.ui.theme import set_theme

FPS = 15
WIDTH, HEIGHT, BAR = 1000, 640, 56
OUT = Path(__file__).resolve().parents[2] / "docs" / "showcase.gif"
frames = Path(tempfile.mkdtemp())
count = 0
caption, keycap = "", ""
hand = QPointF(500, 700)  # the mouse in the window
LOOKS = {"DESKTOP": (215, 0), "LAPTOP": (265, 1), "STUDIO": (165, 2)}
names = {}


def desktop(screen):
    """What is on a made-up screen."""
    image = QImage(480, round(480 * screen.height / screen.width), QImage.Format_RGB32)
    hue, kind = LOOKS[names[screen.pc]]
    w, h = image.width(), image.height()
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, w, h)
    sky.setColorAt(0, QColor.fromHsv(hue, 130, 190))
    sky.setColorAt(1, QColor.fromHsv((hue + 40) % 360, 190, 70))
    p.fillRect(image.rect(), sky)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 28))
    p.drawEllipse(QPointF(w * 0.86, h * 0.2), 90, 90)
    p.drawEllipse(QPointF(w * 0.95, h * 0.55), 120, 120)
    dark = kind != 1 and screen.id == "D1"
    p.setBrush(QColor("#23232b" if dark else "#f6f6fa"))
    p.drawRoundedRect(QRectF(44, 30, 290, h - 112), 8, 8)
    p.setBrush(QColor("#34343f" if dark else "#dedee7"))
    p.drawRoundedRect(QRectF(44, 30, 290, 18), 8, 8)
    for i in range(int((h - 156) // 15)):
        p.setBrush(QColor.fromHsv((hue + i * 47) % 360, 120, 200) if dark else QColor("#b9b9c6"))
        p.drawRoundedRect(QRectF(60 + (i % 3) * 14, 62 + i * 15, 90 + (i * 53) % 140, 6), 3, 3)
    p.setBrush(QColor(16, 16, 22, 220))
    p.drawRect(QRectF(0, h - 18, w, 18))
    p.end()
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPG", 92)
    return bytes(buffer.data().data())


def frame(times=1):
    global count
    app.processEvents()
    image = QImage(WIDTH, HEIGHT + BAR, QImage.Format_RGB32)
    image.fill(QColor("#121216"))
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.drawPixmap(QRectF(0, BAR, WIDTH, HEIGHT), window.grab(), QRectF(window.grab().rect()))
    font = QFont(window.font())
    font.setPixelSize(20)
    font.setWeight(QFont.DemiBold)
    p.setFont(font)
    p.setPen(QColor("#f2f2f7"))
    p.drawText(QRectF(0, 0, WIDTH, BAR), Qt.AlignCenter, caption)
    tip = hand + QPointF(0, BAR)
    if keycap:
        font.setPixelSize(14)
        p.setFont(font)
        cap = QRectF(tip.x() + 20, tip.y() + 14, QFontMetricsF(font).horizontalAdvance(keycap) + 22, 26)
        p.setPen(QPen(QColor("#17171d"), 1))
        p.setBrush(QColor("#ffc21a"))
        p.drawRoundedRect(cap, 6, 6)
        p.drawText(cap, Qt.AlignCenter, keycap)
    if hand.y() < HEIGHT:
        p.setPen(QPen(QColor("#17171d"), 1.3))
        p.setBrush(Qt.white)
        p.drawPolygon(QPolygonF([tip + QPointF(x, y) * 1.15 for x, y in ARROW]))
    p.end()
    for _ in range(times):
        image.save(str(frames / f"{count:04}.png"))
        count += 1


def hold(seconds):
    for _ in range(round(seconds * FPS)):
        pause(0.03)
        frame()


def glide(to, seconds, step=lambda: None):
    """The mouse goes there, slower at both ends."""
    global hand
    start, steps = QPointF(hand), max(1, round(seconds * FPS))
    for i in range(1, steps + 1):
        hand = start + (to - start) * (0.5 - math.cos(math.pi * i / steps) / 2)
        step()
        frame()


def mouse(kind, ctrl=False):
    point = QPointF(view.mapFrom(window, hand))
    held = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
    QApplication.sendEvent(view, QMouseEvent(kind, point, view.mapToGlobal(point), Qt.LeftButton, held,
                                             Qt.ControlModifier if ctrl else Qt.NoModifier))


def spot(key, part=(0.5, 0.4)):
    """A place on a screen, in the window."""
    area = view.area(next(screen for screen in view.screens if screen.key == key))
    return QPointF(view.mapTo(window, QPointF(area.x() + area.width() * part[0], area.y() + area.height() * part[1])))


def drag(way, seconds, ctrl=False):
    mouse(QEvent.MouseButtonPress, ctrl)
    glide(hand + way, seconds, lambda: mouse(QEvent.MouseMove, ctrl))
    hold(0.4)
    mouse(QEvent.MouseButtonRelease, ctrl)
    hold(0.6)


def join(id, name, screens):
    guest = Client(id * 32)
    guest.name = names[guest.id] = name
    guest.screens = [Screen(guest.id, f"D{i + 1}", str(i + 1), *rest) for i, rest in enumerate(screens)]
    guest.join("127.0.0.1", host.port, options["code"])
    wait(lambda: guest.connected)
    for screen in guest.screens:
        guest.share_picture(screen.id, desktop(screen))
    pause(0.05)
    return guest


def fly(places, seconds):
    """The pointer goes over the layout, through these places."""
    steps = round(seconds * FPS / (len(places) - 1))
    for (x1, y1), (x2, y2) in zip(places, places[1:]):
        for i in range(steps):
            part = 0.5 - math.cos(math.pi * i / steps) / 2
            x, y = x1 + (x2 - x1) * part, y1 + (y2 - y1) * part
            screen = next((screen for screen in host.screens if screen.has(x, y)), None)
            if screen:
                view.show_active(screen.key, (x, y))
            frame()


set_theme("Dark")
options = Options(HOME / "showcase")
options.save(role="host", code="204816")
wanted[options["id"]] = (("1", 0, 0, 2560, 1440, True),)
names[options["id"]] = "DESKTOP"
monitors.take_picture = desktop
board.addresses = lambda: ["192.168.1.20"]
window = start_host(options)
window.setMinimumSize(WIDTH, HEIGHT)
window.resize(WIDTH, HEIGHT)
host, view = window.session, window.board.map
host.host.name = "DESKTOP"
host.port = window.board.port = 4777
host.follow.stop()
host.update()
window.board.show_address()
host.port = host.host.server.serverPort()
wait(lambda: view.pictures)
view.show_active((host.id, "D1"), (1500, 700))

caption = "Host on the PC with your mouse and keyboard"
hold(1.6)
caption = "The other PCs join with the code"
hold(0.5)
laptop = join("b", "LAPTOP", ((0, 0, 1920, 1080, True),))
hold(0.9)
studio = join("c", "STUDIO", ((0, 0, 1920, 1080, True), (1920, 0, 1920, 1080, False)))
hold(1.2)

caption = "Drag the screens to where they are on your desk"
one = laptop.id, "D1"
hand = QPointF(430, 560)
glide(spot(one), 0.7)
hold(0.2)
target = next(screen for screen in view.screens if screen.key == one)
scale = view.view[0]
drag(QPointF((-2300 - target.x) * scale, (420 - target.y) * scale), 1.2)
caption, keycap = "Hold Ctrl to snap the edges", "Ctrl"
glide(spot(one), 0.4)
target, scale = next(screen for screen in view.screens if screen.key == one), view.view[0]
drag(QPointF((-1920 - target.x) * scale - 5, (360 - target.y) * scale + 5), 0.9, True)
keycap = ""

caption = "Select several screens and move them together"
first, last = spot((studio.id, "D1"), (0, 0)), spot((studio.id, "D2"), (1, 1))
glide(first + QPointF(8, -34), 0.7)
mouse(QEvent.MouseButtonPress)
glide(last + QPointF(16, 26), 0.9, lambda: mouse(QEvent.MouseMove))
hold(0.3)
mouse(QEvent.MouseButtonRelease)
glide(spot((studio.id, "D1")), 0.5)
keycap = "Ctrl"
target, scale = next(screen for screen in view.screens if screen.key == (studio.id, "D1")), view.view[0]
drag(QPointF((-640 - target.x) * scale + 4, (-1080 - target.y) * scale - 4), 1.2, True)
keycap = ""
view.select(())

caption = "Set how fast the pointer is on each PC"
slider = window.findChild(SpeedSlider)
place = QPointF(slider.mapTo(window, QPointF(slider.width() * 0.3, slider.height() / 2)))
glide(place, 0.7)
start = hand.x()
glide(hand + QPointF(40, 0), 0.8, lambda: slider.setValue(10 + round((hand.x() - start) / 5)))
hold(0.5)

caption = "Move over an edge: mouse and keyboard go to the next PC"
hand = QPointF(500, 900)
fly([(1500, 700), (300, 800), (-900, 900), (-300, 700), (500, 500), (700, -400), (2100, -600), (1700, 300),
     (1500, 700)], 6)
hold(0.5)

palette = "split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                "-i", str(frames / "%04d.png"), "-vf", palette, str(OUT)], check=True)
print(f"{OUT}: {count / FPS:.0f} s, {OUT.stat().st_size / 1e6:.1f} MB")
for guest in (laptop, studio):
    guest.stop()
window.close()
shutil.rmtree(frames)
