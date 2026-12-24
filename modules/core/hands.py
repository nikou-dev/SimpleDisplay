"""Does on this PC what the host asks: moves the pointer, clicks, scrolls and types."""
import ctypes

from modules.core.win import (MARK, SM_MOUSEPRESENT, SM_SWAPBUTTON, Input, KeyInput, MouseInput, desktop, user32)

# down, up, extra data
BUTTONS = {"left": (0x0002, 0x0004, 0), "right": (0x0008, 0x0010, 0), "middle": (0x0020, 0x0040, 0),
           "x1": (0x0080, 0x0100, 1), "x2": (0x0080, 0x0100, 2)}
MOVE, WHEEL, HWHEEL, ALL_SCREENS, ABSOLUTE = 0x0001, 0x0800, 0x1000, 0x4000, 0x8000
KEY_EXTENDED, KEY_UP, KEY_BY_PLACE = 0x0001, 0x0002, 0x0008
RIGHT_ALT = 0xA5
FARTHEST = 100_000
SPI_GETMOUSEKEYS, SPI_SETMOUSEKEYS = 0x0036, 0x0037
MOUSE_KEYS_ON, MOUSE_KEYS_READY = 0x01, 0x02


class MouseKeys(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        "cbSize", "dwFlags", "iMaxSpeed", "iTimeToMaxSpeed", "iCtrlSpeed", "dwReserved1", "dwReserved2")]


def key(vk, scan, extended, down):
    flags = (KEY_EXTENDED if extended else 0) | (0 if down else KEY_UP)
    # Letters and signs go by the place of the key, so this PC types what its own keyboard layout says.
    if scan and (0x30 <= vk <= 0x5A or 0xBA <= vk <= 0xE2 or vk == RIGHT_ALT):
        flags |= KEY_BY_PLACE
    return "key", vk, scan, flags


def mouse(flags, dx=0, dy=0, data=0):
    return "mouse", dx, dy, data, flags


def send_input(events):
    """Windows ignores this while a program that runs as administrator is in front."""
    inputs = (Input * len(events))()
    for slot, (kind, *values) in zip(inputs, events):
        if kind == "key":
            vk, scan, flags = values
            slot.type, slot.ki = 1, KeyInput(vk, scan, flags, 0, MARK)
        else:
            dx, dy, data, flags = values
            slot.type, slot.mi = 0, MouseInput(dx, dy, data & 0xFFFFFFFF, flags, 0, MARK)
    user32.SendInput(len(inputs), inputs, ctypes.sizeof(Input))


class ShownPointer:
    """Windows hides the pointer on a PC without a mouse. With Mouse Keys on, it shows it again."""

    def __init__(self):
        self.before = None

    def show(self):
        if self.before is None and not user32.GetSystemMetrics(SM_MOUSEPRESENT):
            now = MouseKeys(cbSize=ctypes.sizeof(MouseKeys))
            user32.SystemParametersInfoW(SPI_GETMOUSEKEYS, now.cbSize, ctypes.byref(now), 0)
            self.before = now.dwFlags
            now.dwFlags = MOUSE_KEYS_ON | MOUSE_KEYS_READY
            user32.SystemParametersInfoW(SPI_SETMOUSEKEYS, now.cbSize, ctypes.byref(now), 0)

    def restore(self):
        if self.before is not None:
            now = MouseKeys(cbSize=ctypes.sizeof(MouseKeys))
            user32.SystemParametersInfoW(SPI_GETMOUSEKEYS, now.cbSize, ctypes.byref(now), 0)
            now.dwFlags, self.before = self.before, None
            user32.SystemParametersInfoW(SPI_SETMOUSEKEYS, now.cbSize, ctypes.byref(now), 0)


def whole(value, most):
    return type(value) is int and abs(value) <= most


class Hands:
    def __init__(self):
        self.send = send_input
        self.shown = ShownPointer()
        self.undo = {}  # what is down on this PC, and how to let it go
        self.actions = {"move": self.move, "button": self.button, "wheel": self.wheel, "key": self.key,
                        "enter": lambda _: self.shown.show(), "release": lambda _: self.release()}

    def handle(self, message):
        action = self.actions.get(message["type"])
        if action:
            action(message)

    def move(self, message):
        x, y = message.get("x"), message.get("y")
        if not whole(x, FARTHEST) or not whole(y, FARTHEST):
            return
        left, top, width, height = desktop()
        if width > 0 and height > 0:
            # Windows wants 0 to 65535 over all screens. Half a pixel more lands in the middle of the right one.
            self.send([mouse(MOVE | ABSOLUTE | ALL_SCREENS, ((x - left) * 2 + 1) * 32768 // width,
                             ((y - top) * 2 + 1) * 32768 // height)])

    def button(self, message):
        name, down = message.get("button"), message.get("down") is True
        if not isinstance(name, str) or name not in BUTTONS:
            return
        if name in ("left", "right") and user32.GetSystemMetrics(SM_SWAPBUTTON):
            name = "right" if name == "left" else "left"  # the host already swapped them if it does that
        press, let_go, data = BUTTONS[name]
        self.hold(name, down, mouse(press, data=data), mouse(let_go, data=data))

    def press_again(self, name):
        """A click of this PC itself, that landed on the window that hides the pointer. It comes up by itself."""
        if user32.GetSystemMetrics(SM_SWAPBUTTON):
            name = {"left": "right", "right": "left"}.get(name, name)
        press, _, data = BUTTONS[name]
        self.send([mouse(press, data=data)])

    def wheel(self, message):
        amount = message.get("amount")
        if whole(amount, 0x7FFF):
            self.send([mouse(HWHEEL if message.get("sideways") is True else WHEEL, data=amount)])

    def key(self, message):
        vk, scan = message.get("vk"), message.get("scan")
        extended, down = message.get("extended") is True, message.get("down") is True
        if whole(vk, 254) and vk > 0 and whole(scan, 255) and scan >= 0:
            self.hold((vk, scan, extended), down, key(vk, scan, extended, True), key(vk, scan, extended, False))

    def hold(self, name, down, press, let_go):
        """Down again means that the key repeats. Only what went down here goes up again."""
        if down:
            self.undo[name] = let_go
            self.send([press])
        elif name in self.undo:
            self.send([self.undo.pop(name)])

    def release(self):
        """Lets go of everything, so no key hangs when the host is gone."""
        if self.undo:
            self.send(list(self.undo.values()))
        self.undo.clear()

    def close(self):
        self.release()
        self.shown.restore()
