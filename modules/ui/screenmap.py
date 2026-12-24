"""All screens next to each other, like they are on the layout. On the host they can be dragged."""
from PySide6.QtCore import QBuffer, QEasingCurve, QIODevice, QLineF, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImageReader, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QWidget

from modules.core.layout import settle, shifted, snap
from modules.ui.theme import color, pc_color

SNAP = 9  # how close edges have to be, in pixels of the window
CLICK = 4  # a press that moves less is a click, in pixels of the window
WIDEST = 330  # a screen, in pixels of the window
FILL = 0.7  # how much of the map the screens may take, so there is room to drag them
GRID = 26
ROUND = 7
BIGGEST_PICTURE = 1024
ARROW = ((0, 0), (0, 16), (3.8, 12.6), (6.4, 18.4), (9, 17.3), (6.5, 11.6), (11.5, 11.2))


def read_picture(data):
    """A picture from another PC, or None. Its size is checked before anything is unpacked."""
    buffer = QBuffer()
    buffer.setData(data)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, b"jpg")
    size = reader.size()
    if not size.isValid() or max(size.width(), size.height()) > BIGGEST_PICTURE:
        return None
    image = reader.read()
    return None if image.isNull() else image


class ScreenMap(QWidget):
    moved = Signal(object)  # {(PC, screen): its new place on the layout}

    def __init__(self, editable=False):
        super().__init__()
        self.editable = editable
        self.setMinimumSize(360, 300)
        self.setMouseTracking(editable)
        self.setFocusPolicy(Qt.StrongFocus if editable else Qt.NoFocus)
        self.setAccessibleName("Layout of the screens")
        self.names, self.numbers, self.screens = {}, {}, []
        self.pictures = {}
        self.active, self.place = None, None
        self.view = None  # scale, and the place on the layout that is in the middle
        self.target = None
        self.animation = QVariantAnimation(self, duration=220, easingCurve=QEasingCurve.OutCubic)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self.step)
        self.selected = set()
        self.drag = []  # the screens as they were
        self.now = []  # where they are dragged to
        self.landing = []  # where they go when they are dropped there
        self.press = self.mouse = QPointF()  # in the window
        self.grip = QPointF()  # the press, on the layout
        self.far = False  # whether it is more than a click
        self.band = None  # what is pressed on empty space: the selection before
        self.lines = []

    # What it shows

    def show_layout(self, names, screens):
        self.names, self.screens = dict(names), list(screens)
        self.numbers = {pc: number for number, pc in enumerate(names)}
        there = {screen.key for screen in screens}
        self.pictures = {key: picture for key, picture in self.pictures.items() if key in there}
        if self.active not in there:
            self.active = self.place = None
        self.selected &= there
        if any(screen.key not in there for screen in self.drag):
            self.stop_drag()
        if not self.drag:
            self.fit(True)
        self.update()

    def show_picture(self, pc, screen, data):
        picture = read_picture(data) if data else None
        if picture:
            self.pictures[pc, screen] = picture
        elif not data:
            self.pictures.pop((pc, screen), None)
        self.update()

    def show_active(self, key, place):
        if (key, place) != (self.active, self.place):
            self.active, self.place = key, place
            self.update()

    # From the layout to the window and back

    def fit(self, smooth):
        if not self.screens or not self.width() or not self.height():
            self.view = None
            return
        left, top = min(screen.x for screen in self.screens), min(screen.y for screen in self.screens)
        right, bottom = max(screen.right for screen in self.screens), max(screen.bottom for screen in self.screens)
        scale = min(self.width() * FILL / (right - left), (self.height() - 56) * FILL / (bottom - top),
                    WIDEST / max(screen.width for screen in self.screens))
        self.target = scale, (left + right) / 2, (top + bottom) / 2
        self.animation.stop()
        if smooth and self.view and self.isVisible():
            self.start = self.view
            self.animation.start()
        else:
            self.view = self.target

    def step(self, part):
        if self.target and self.view:
            self.view = tuple(a + (b - a) * part for a, b in zip(self.start, self.target))
            self.update()

    def middle(self):
        return QPointF(self.width() / 2, self.height() / 2 - (18 if self.editable else 0))

    def area(self, screen):
        scale, x, y = self.view
        middle = self.middle()
        return QRectF(middle.x() + (screen.x - x) * scale, middle.y() + (screen.y - y) * scale,
                      screen.width * scale, screen.height * scale)

    def on_layout(self, point):
        scale, x, y = self.view
        middle = self.middle()
        return QPointF((point.x() - middle.x()) / scale + x, (point.y() - middle.y()) / scale + y)

    # Dragging

    def screen_at(self, point):
        if not self.view:
            return None
        return next((screen for screen in reversed(self.screens) if self.area(screen).contains(point)), None)

    def others(self):
        keys = {screen.key for screen in self.drag}
        return [screen for screen in self.screens if screen.key not in keys]

    def mousePressEvent(self, event):
        if not self.editable or event.button() != Qt.LeftButton or not self.view:
            return
        adding = bool(event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
        self.press = self.mouse = event.position()
        self.far = False
        screen = self.screen_at(self.press)
        if not screen:
            self.band = set(self.selected) if adding else set()
            self.select(self.band)
            return
        self.animation.stop()
        if screen.key not in self.selected and not adding:
            self.select({screen.key})
        keys = self.selected if screen.key in self.selected else {screen.key}
        self.drag = self.now = self.landing = [other for other in self.screens if other.key in keys]
        self.grip = self.on_layout(self.press)
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag or self.band is not None:
            self.mouse = QPointF(min(max(event.position().x(), 0), self.width()),
                                 min(max(event.position().y(), 0), self.height()))
            self.far = self.far or (self.mouse - self.press).manhattanLength() >= CLICK
            if self.drag and self.far:
                self.follow(bool(event.modifiers() & Qt.ControlModifier))
            elif self.far:
                area = QRectF(self.press, self.mouse).normalized()
                self.select(self.band | {screen.key for screen in self.screens if self.area(screen).intersects(area)})
        elif self.editable:
            self.setCursor(Qt.OpenHandCursor if self.screen_at(event.position()) else Qt.ArrowCursor)

    def select(self, keys):
        self.selected = set(keys)
        self.update()

    def follow(self, snapping):
        way = self.on_layout(self.mouse) - self.grip
        self.now, self.lines = shifted(self.drag, round(way.x()), round(way.y())), []
        if snapping:
            self.now, self.lines = snap(self.now, self.others(), SNAP / self.view[0])
        self.landing = settle(self.now, self.others())
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.drag:
            before, after, far = self.drag, self.landing, self.far
            self.stop_drag()
            if far and after != before:
                places = {screen.key: screen for screen in after}
                self.screens = [places.get(screen.key, screen) for screen in self.screens]
                self.moved.emit({screen.key: (screen.x, screen.y) for screen in after})
            elif not far:
                self.click(event)
            self.fit(True)
        self.band = None
        self.update()
        self.mouseMoveEvent(event)

    def click(self, event):
        key = self.screen_at(self.press).key
        if event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            self.select(self.selected ^ {key})
        else:
            self.select({key})

    def stop_drag(self):
        self.drag = self.now = self.landing = []
        self.lines = []
        self.unsetCursor()
        self.update()

    def keyPressEvent(self, event):
        if self.drag and self.far and event.key() == Qt.Key_Control:
            self.follow(True)
        elif event.key() == Qt.Key_Escape:
            if self.drag:
                self.stop_drag()
            else:
                self.band = None
                self.select(())
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if self.drag and self.far and event.key() == Qt.Key_Control:
            self.follow(False)
        else:
            super().keyReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.drag:
            self.fit(False)

    # Painting

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(color("card edge"))
        painter.setBrush(color("map"))
        painter.drawRoundedRect(frame, 14, 14)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color("dot"))
        for x in range(GRID // 2 + self.width() % GRID // 2, self.width() - 6, GRID):
            for y in range(GRID // 2 + self.height() % GRID // 2, self.height() - 6, GRID):
                painter.drawEllipse(QPointF(x, y), 1.1, 1.1)
        if self.view:
            painter.setClipRect(self.rect().adjusted(1, 1, -1, -1))
            for screen in self.others() if self.drag else self.screens:
                self.paint_screen(painter, screen)
            if self.drag:
                self.paint_drag(painter)
            elif self.place and self.active:
                self.paint_pointer(painter)
            if self.band is not None and self.far:
                edge = color("accent")
                painter.setPen(QPen(edge, 1.2))
                edge.setAlphaF(0.12)
                painter.setBrush(edge)
                painter.drawRect(QRectF(self.press, self.mouse).normalized())
        if self.editable:
            painter.setPen(color("faint text"))
            painter.drawText(self.rect().adjusted(12, 0, -12, -14), Qt.AlignHCenter | Qt.AlignBottom,
                             "Drag screens to move them. Hold Ctrl to snap them to the edges of others.\n"
                             "To select several, drag over empty space or Ctrl+click them.")

    def paint_drag(self, painter):
        if self.landing != self.now:  # it lies on another screen, so show where it will go
            painter.setPen(QPen(color("accent"), 1.6, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            for screen in self.landing:
                painter.drawRoundedRect(self.area(screen).adjusted(1.5, 1.5, -1.5, -1.5), ROUND, ROUND)
            painter.setOpacity(0.72)
        for screen in self.now:
            self.paint_screen(painter, screen, True)
        painter.setOpacity(1)
        scale, x, y = self.view
        middle = self.middle()
        painter.setPen(QPen(color("accent"), 1.4))
        for x1, y1, x2, y2 in self.lines:
            line = QLineF(middle.x() + (x1 - x) * scale, middle.y() + (y1 - y) * scale,
                          middle.x() + (x2 - x) * scale, middle.y() + (y2 - y) * scale)
            line.setLength(line.length() + 14)
            line = QLineF(line.p2(), line.p1())
            line.setLength(line.length() + 14)
            painter.drawLine(line)

    def paint_screen(self, painter, screen, dragged=False):
        area = self.area(screen).adjusted(1.5, 1.5, -1.5, -1.5)  # touching screens stay apart to the eye
        shape = QPainterPath()
        shape.addRoundedRect(area, ROUND, ROUND)
        own = pc_color(self.numbers.get(screen.pc, 0))
        picture = self.pictures.get(screen.key)
        if picture:
            painter.save()
            painter.setClipPath(shape, Qt.IntersectClip)
            ratio = self.devicePixelRatioF()
            size = QSize(max(1, round(area.width() * ratio)), max(1, round(area.height() * ratio)))
            painter.drawImage(area, picture.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
            painter.restore()
        else:
            painter.fillPath(shape, QBrush(color("screen")))
        lit = screen.key == self.active and not self.drag or dragged
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color("lit") if lit else own, 2.6 if lit else 1.6))
        painter.drawPath(shape)
        if screen.key in self.selected and not dragged:
            chosen = color("icon")
            painter.setPen(QPen(chosen, 1.8))
            chosen.setAlphaF(0.16)
            painter.setBrush(chosen)
            painter.drawRoundedRect(area.adjusted(3, 3, -3, -3), ROUND - 2, ROUND - 2)
        self.paint_caption(painter, screen, area, own)

    def paint_caption(self, painter, screen, area, own):
        several = sum(other.pc == screen.pc for other in self.screens) > 1
        name = self.names.get(screen.pc, "PC")
        bold, small = QFont(self.font()), QFont(self.font())
        bold.setPixelSize(12)
        bold.setWeight(QFont.DemiBold)
        small.setPixelSize(11)
        room = area.width() - 12
        if room < 84 or area.height() < 30:  # too small for words
            painter.setPen(Qt.NoPen)
            painter.setBrush(own)
            painter.drawEllipse(area.center(), 4, 4)
            return
        ending = f" · {screen.name}" if several else ""
        metrics = QFontMetricsF(bold)
        title = metrics.elidedText(name, Qt.ElideRight, room - 30 - metrics.horizontalAdvance(ending)) + ending
        size = QFontMetricsF(small).elidedText(f"{screen.width} × {screen.height}", Qt.ElideRight, room - 18)
        with_size = area.height() >= 52
        width = min(room, max(metrics.horizontalAdvance(title) + 14,
                              QFontMetricsF(small).horizontalAdvance(size) if with_size else 0) + 18)
        height = 38 if with_size else 22
        chip = QRectF(area.left() + 6, area.bottom() - height - 6, width, height)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 18, 23, 215))  # dark on every theme, because it lies on a picture
        painter.drawRoundedRect(chip, 6, 6)
        painter.setBrush(own)
        painter.drawEllipse(QPointF(chip.left() + 12, chip.top() + 12), 3.6, 3.6)
        painter.setFont(bold)
        painter.setPen(QColor("#f2f2f7"))
        painter.drawText(QRectF(chip.left() + 21, chip.top() + 3, width - 24, 18), Qt.AlignVCenter, title)
        if with_size:
            painter.setFont(small)
            painter.setPen(QColor("#b4b4c0"))
            painter.drawText(QRectF(chip.left() + 9, chip.top() + 19, width - 12, 16), Qt.AlignVCenter, size)
        painter.setFont(self.font())

    def paint_pointer(self, painter):
        scale, x, y = self.view
        tip = self.middle() + QPointF((self.place[0] - x) * scale, (self.place[1] - y) * scale)
        painter.setPen(QPen(QColor("#17171d"), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(color("lit"))
        painter.drawPolygon(QPolygonF([tip + QPointF(a, b) for a, b in ARROW]))
