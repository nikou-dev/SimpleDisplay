"""Decides which PC gets the mouse and the keyboard. It runs on the host, inside the hooks of hooks.py.

Every function that starts with "on_" says whether Windows should forget about the event, because it was for
another PC or because the pointer was put somewhere else.
"""
import math
import threading
import time

from modules.core.layout import clamp, travel

REPEAT = 1.5  # seconds; a key that is held down repeats faster than this


class Pointer:
    def __init__(self, home, windows, say):
        """windows: put(x, y), park() and is_confined(). say(pc, message) must return at once."""
        self.home, self.windows, self.say = home, windows, say
        self.lock = threading.RLock()  # the hooks have their own thread
        self.screens = []
        self.away = None  # the screen of another PC that has the pointer
        self.x = self.y = 0  # where it is there, on the layout
        self.left_at = None  # where it left this PC
        self.held = {}  # each key and button that is down: the PC that knows about it, and since when
        self.paused = False
        self.speeds = {}  # of the pointer on each PC; 1 is like at home
        self.rest = [0.0, 0.0]  # the part of a pixel that is still to go

    # From the app

    def set_screens(self, screens):
        with self.lock:
            self.screens = list(screens)
            if self.away:
                now = next((screen for screen in screens if screen.key == self.away.key), None)
                if now:
                    self.x = clamp(self.x - self.away.x + now.x, now.x, now.right - 1)
                    self.y = clamp(self.y - self.away.y + now.y, now.y, now.bottom - 1)
                    self.away = now
                else:
                    self.come_home()

    def pause(self, paused):
        with self.lock:
            self.paused = paused
            if paused:
                self.come_home()

    def come_home(self):
        """Whatever happens, this gives the mouse and the keyboard back to this PC."""
        with self.lock:
            if self.away:
                pc, self.away = self.away.pc, None
                self.say(pc, {"type": "release"})
                self.windows.put(*self.left_at)

    def forget(self):
        """For the lock screen: keys that come up there are never seen here."""
        with self.lock:
            self.come_home()
            self.held.clear()

    # From the hooks

    def on_move(self, old, new):
        with self.lock:
            if self.away:
                self.move_away(new[0] - old[0], new[1] - old[1])
                return True
            return not self.paused and self.move_home(old, new)

    def move_away(self, dx, dy):
        speed = self.speeds.get(self.away.pc, 1)
        for i, step in enumerate((dx, dy)):
            self.rest[i] += step * speed
        dx, dy = (math.trunc(rest) for rest in self.rest)
        self.rest = [self.rest[0] - dx, self.rest[1] - dy]
        screen, x, y = travel(self.screens, self.away, self.x + dx, self.y + dy, self.only_pc())
        if screen.pc == self.home:
            self.say(self.away.pc, {"type": "leave"})
            self.away = None
            self.windows.put(*screen.real(x, y))
        else:
            self.go(screen, x, y)

    def move_home(self, old, new):
        here = next((screen for screen in self.screens if screen.pc == self.home and screen.has_real(*old)), None)
        if not here or here.has_real(*new):
            return False
        want = new[0] - here.left + here.x, new[1] - here.top + here.y
        screen, x, y = travel(self.screens, here, *want, self.only_pc())
        native = next((other for other in self.screens if other.pc == self.home and other.has_real(*new)), None)
        if screen is (native or here) or self.windows.is_confined():
            return False  # Windows does the same, or a game keeps the pointer in its window
        if screen.pc == self.home:
            self.windows.put(*screen.real(x, y))
        else:
            self.left_at = old
            self.windows.park()
            self.go(screen, x, y)
        return True

    def go(self, screen, x, y):
        if not self.away or self.away.pc != screen.pc:
            if self.away:
                self.say(self.away.pc, {"type": "leave"})
            self.say(screen.pc, {"type": "enter"})
            self.rest = [0.0, 0.0]
        self.away, self.x, self.y = screen, x, y
        x, y = screen.real(x, y)
        self.say(screen.pc, {"type": "move", "x": x, "y": y})

    def only_pc(self):
        """With a button down the pointer stays on its PC: a window can't be dragged to another one."""
        if any(isinstance(name, str) for name in self.held):
            return self.away.pc if self.away else self.home
        return None

    def on_button(self, name, down):
        with self.lock:
            pc = self.owner(name, down)
            if pc != self.home:
                self.say(pc, {"type": "button", "button": name, "down": down})
            return pc != self.home

    def on_wheel(self, amount, sideways):
        with self.lock:
            if self.away:
                self.say(self.away.pc, {"type": "wheel", "amount": amount, "sideways": sideways})
            return bool(self.away)

    def on_key(self, vk, scan, extended, down):
        with self.lock:
            pc = self.owner((vk, scan, extended), down)
            if pc != self.home:
                self.say(pc, {"type": "key", "vk": vk, "scan": scan, "extended": extended, "down": down})
            return pc != self.home

    def owner(self, name, down):
        """A key goes up on the PC where it went down, also when the pointer is somewhere else by then."""
        if not down:
            return self.held.pop(name, (self.home, 0))[0]
        now = time.monotonic()
        pc, since = self.held.get(name, (None, 0))
        if pc is None or isinstance(name, str) or now - since > REPEAT:  # not a repeat, but pressed again
            pc = self.away.pc if self.away else self.home
        self.held[name] = pc, now
        return pc
