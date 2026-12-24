"""Everything that runs while this PC is a host, or has joined one. The window only shows it."""
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal

from modules.core.client import Client
from modules.core.clipboard import Clipboard
from modules.core.discovery import Answerer, Finder
from modules.core.hands import Hands
from modules.core.hooks import Hooks, Pointing
from modules.core.host import Host
from modules.core.layout import arrange
from modules.core.monitors import Camera, monitors
from modules.core.pointer import Pointer
from modules.core.secure import Identity
from modules.core.win import cursor, is_button_down, is_locked

IDLE = 3  # seconds until the pointer of a client hides again after somebody used its own mouse
AGAIN = 3000  # milliseconds between tries to get back to the host
FOREVER = ("bye", "code", "stranger", "version", "self")  # reasons not to try again


class Session(QObject):
    """What a host and a client have in common: their own screens, pictures and clipboard."""
    changed = Signal()  # names or screens
    picture = Signal(str, str, bytes)  # PC, screen, JPEG; an empty one takes the picture away
    active = Signal(object, object)  # the screen with the pointer: (PC, screen), and the place on it if known

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.options, self.id = options, options["id"]
        self.names, self.screens = {}, []
        self.shown = True  # whether the window is there to look at
        self.own = monitors(self.id)
        self.camera = Camera(self)
        self.camera.screens = self.own
        self.camera.taken.connect(self.share_picture)
        self.board = Clipboard(self)
        self.board.on = options["clipboard"]
        self.board.copied.connect(self.share_text)
        self.watch = QTimer(self, interval=2000)
        self.watch.timeout.connect(self.check_monitors)
        self.watch.start()

    def check_monitors(self):
        own = monitors(self.id)
        if own and own != self.own:
            self.own = self.camera.screens = own
            self.own_changed()

    def show(self, shown):
        self.shown = shown
        self.apply()

    def apply_options(self):
        self.board.on = self.options["clipboard"]
        if not self.options["pictures"]:
            self.camera.look(False)
            for screen in self.own:
                self.share_picture(screen.id, b"", True)
        self.apply()

    def share_picture(self, screen, picture, sure=False):
        if sure or self.options["pictures"]:  # one can still be on its way when they are switched off
            self.picture.emit(self.id, screen, picture)
            self.send_picture(screen, picture)

    def close(self):
        self.watch.stop()
        self.camera.close()


class Hosting(Session):
    left = Signal(str)  # name of a PC that is gone without asking
    parked = Signal(bool)  # whether the pointer of this PC has to be hidden
    fresh = Signal()  # the hooks have something to send

    def __init__(self, options, parent=None, port=None, hooks=Hooks, windows=None):
        super().__init__(options, parent)
        self.identity = Identity(options.folder)
        self.host = Host(self.identity, self.id, options["code"], self)
        self.port = self.host.listen() if port is None else self.host.listen(port)
        self.answerer = Answerer(self.host.name, self.port, self.identity.digest, self)
        self.windows = windows or Pointing()
        self.queue = deque()
        self.waiting = False
        self.is_parked = False
        self.pointer = Pointer(self.id, self.windows, self.put_in_queue)
        self.pointer.speeds = {pc: speed / 10 for pc, speed in options["speeds"].items()}
        self.wanted = None
        self.there = None

        self.fresh.connect(self.flush)
        self.host.changed.connect(self.update)
        self.host.left.connect(self.left)
        self.host.frozen.connect(self.lose)
        self.host.looking.connect(self.apply)
        self.host.picture.connect(self.pass_picture)
        self.host.clipboard.connect(self.board.put)
        self.follow = QTimer(self, interval=33)
        self.follow.timeout.connect(self.look_where)
        self.follow.start()
        self.guard = QTimer(self, interval=400)
        self.guard.timeout.connect(self.check_lock)
        self.guard.start()
        self.update()
        self.apply()
        self.hooks = hooks(self.pointer)
        self.works = self.hooks.start()

    # The layout

    def update(self):
        self.names = {self.id: self.host.name, **{pc.id: pc.name for pc in self.host.pcs.values()}}
        everything = [*self.own, *(screen for pc in self.host.pcs.values() for screen in pc.screens)]
        self.screens = arrange(everything, self.options["places"])
        self.pointer.set_screens(self.screens)
        self.host.say_all({"type": "layout", "pcs": list(self.names.items()), "screens": [
            [screen.pc, screen.id, screen.name, screen.width, screen.height, screen.primary, screen.x, screen.y]
            for screen in self.screens]})
        self.host.say_all({"type": "wanted", "on": bool(self.wanted)})
        self.there = None  # so everybody hears again where the pointer is
        self.options.save()
        self.changed.emit()

    own_changed = update

    def set_speed(self, pc, speed):
        """In tenths."""
        self.pointer.speeds[pc] = speed / 10
        self.options["speeds"][pc] = speed
        self.options.save()

    def move_screens(self, moved):
        """moved: {(PC, screen): (x, y)}"""
        for screen in self.screens:
            place = moved.get(screen.key, (screen.x, screen.y))
            self.options["places"].setdefault(screen.pc, {})[screen.id] = list(place)
        self.update()

    def line_up(self):
        """All PCs next to each other again, with their screens like Windows has them."""
        for pc in self.names:
            self.options["places"].pop(pc, None)
        self.update()

    # The pointer

    def put_in_queue(self, pc, message):
        """Called by the hooks, in their thread."""
        self.queue.append((pc, message))
        if not self.waiting:
            self.waiting = True
            self.fresh.emit()

    def flush(self):
        self.waiting = False
        ready = []
        while self.queue:
            pc, message = self.queue.popleft()
            # Of moves that came together, only the last one matters.
            if ready and message["type"] == "move" and ready[-1][1]["type"] == "move" and ready[-1][0] == pc:
                ready.pop()
            ready.append((pc, message))
        for pc, message in ready:
            self.host.say(pc, message)
        away = self.pointer.away is not None
        if away != self.is_parked:
            self.is_parked = away
            self.parked.emit(away)

    def lose(self, pc):
        """That PC doesn't answer, so the pointer must not stay there."""
        away = self.pointer.away
        if away and away.pc == pc:
            self.pointer.come_home()

    def check_lock(self):
        if is_locked():
            self.pointer.forget()

    def look_where(self):
        away = self.pointer.away
        if away:
            key, place = away.key, (self.pointer.x, self.pointer.y)
        else:
            x, y = cursor()
            screen = next((screen for screen in self.screens if screen.pc == self.id and screen.has_real(x, y)), None)
            if not screen:
                return
            key, place = screen.key, (x - screen.left + screen.x, y - screen.top + screen.y)
        if key != self.there:
            self.there = key
            self.host.say_all({"type": "active", "pc": key[0], "screen": key[1]})
        if self.shown:
            self.active.emit(key, place)

    # What is shared

    def apply(self):
        wanted = self.shown or any(pc.looking for pc in self.host.pcs.values())
        if wanted != self.wanted:
            self.wanted = wanted
            self.host.say_all({"type": "wanted", "on": wanted})
        self.follow.setInterval(33 if self.shown else 150)
        self.camera.look(wanted and self.options["pictures"])

    def pass_picture(self, pc, screen, picture):
        self.host.share_picture(pc, screen, picture)
        self.picture.emit(pc, screen, picture)

    def send_picture(self, screen, picture):
        self.host.share_picture(self.id, screen, picture)

    def share_text(self, text):
        self.host.share_text(text)

    def close(self):
        self.pointer.come_home()
        self.hooks.stop()
        self.flush()
        self.follow.stop()
        self.guard.stop()
        super().close()
        self.answerer.close()
        self.host.close()


class Joining(Session):
    parked = Signal(bool)  # whether the pointer of this PC has to be hidden, because it is on another one
    status = Signal(str)  # "joined", "trying", or the reason why it is not connected

    def __init__(self, options, parent=None, hands=None):
        super().__init__(options, parent)
        self.client = Client(self.id, self)
        self.client.screens = self.own
        self.hands = hands or Hands()
        self.finder = Finder(self)
        self.finder.start()
        self.wanted = False
        self.is_here = self.is_parked = False
        self.last, self.used = None, 0  # where the pointer is, and when somebody moved it here
        self.hide = QTimer(self, interval=50)
        self.hide.timeout.connect(self.check_pointer)
        self.again = QTimer(self, interval=AGAIN, singleShot=True)
        self.again.timeout.connect(self.come_back)

        self.client.joined.connect(self.joined)
        self.client.failed.connect(self.failed)
        self.client.layout.connect(self.set_layout)
        self.client.active.connect(lambda key: self.active.emit(key, None))
        self.client.picture.connect(self.picture)
        self.client.wanted.connect(self.want)
        self.client.clipboard.connect(self.board.put)
        self.client.input.connect(self.take_input)

    @property
    def connected(self):
        return self.client.connected

    def join(self, address, port, code):
        self.again.stop()
        self.client.join(address, port, code)

    def come_back(self):
        """To the host from the last time, also when its address is another one now."""
        known = self.options["host"]
        if known and not self.connected:
            _, address, port = self.finder.found.get(known["digest"], ("", known["address"], known["port"]))
            self.client.join(address, port, known=known)
            self.status.emit("trying")

    def stop_trying(self):
        self.again.stop()
        self.client.stop()

    def take_input(self, message):
        if message["type"] == "enter":
            self.is_here = True
            self.park(False)
        self.hands.handle(message)
        if message["type"] in ("leave", "release"):
            self.is_here, self.last, self.used = False, cursor(), 0
            self.check_pointer()

    def check_pointer(self):
        """The pointer hides while it is on another PC. The own mouse of this PC brings it back for a moment."""
        if self.is_here:
            return
        place, now = cursor(), time.monotonic()
        if place != self.last or is_button_down():
            self.last, self.used = place, now
            self.park(False)
        elif now - self.used > IDLE:
            self.park(True)

    def park(self, parked):
        if parked != self.is_parked:
            self.is_parked = parked
            self.parked.emit(parked)

    def show_for_click(self):
        """Somebody clicks with the own mouse of this PC, where the pointer was hidden."""
        self.used = time.monotonic()
        self.park(False)

    def joined(self, host):
        self.options.save(host=dict(host))
        self.finder.stop()
        self.is_here, self.last, self.used = False, cursor(), time.monotonic()
        self.hide.start()
        self.tell_looking()
        self.status.emit("joined")

    def failed(self, reason):
        self.hide.stop()
        self.park(False)
        self.hands.close()
        self.want(False)
        self.names, self.screens = {}, []
        self.finder.start()
        if self.options["host"] and reason not in FOREVER:
            self.again.start()
        self.status.emit(reason)

    def leave(self):
        """On purpose, so it doesn't come back by itself."""
        self.stop_trying()
        self.options.save(host={})
        self.failed("left")

    def set_layout(self, names, screens):
        self.names, self.screens = names, screens
        self.changed.emit()

    def own_changed(self):
        self.client.set_screens(self.own)

    def show(self, shown):
        super().show(shown)
        self.tell_looking()

    def tell_looking(self):
        self.client.say({"type": "looking", "on": self.shown})

    def want(self, wanted):
        self.wanted = wanted
        self.apply()

    def apply(self):
        self.camera.look(self.options["pictures"] and self.connected and (self.wanted or self.shown))

    def send_picture(self, screen, picture):
        self.client.share_picture(screen, picture)

    def share_text(self, text):
        self.client.say({"type": "clipboard", "text": text})

    def close(self):
        self.stop_trying()
        self.hide.stop()
        self.park(False)
        self.hands.close()
        self.finder.stop()
        super().close()
