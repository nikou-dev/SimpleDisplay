"""python -m modules.tests.try_pointer

Tries the real hooks. This one does move the pointer of this PC, for about two seconds, and presses F24, which
does nothing. What comes over to the client is only written down.
"""
from modules.tests.fakes import (HOME, check, finish, make_joining, pause, real_monitors, sent, session, wait,
                                 wanted)
from modules.core import win
from modules.core.hands import Hands
from modules.core.options import Options
from modules.core.session import Hosting

session.cursor = win.cursor


def move(dx, dy):
    """Like a real mouse: without the mark."""
    event = win.Input(type=0)
    event.mi = win.MouseInput(dx, dy, 0, 1, 0, 0)
    win.user32.SendInput(1, event, win.ctypes.sizeof(win.Input))


def press(down):
    event = win.Input(type=1)
    event.ki = win.KeyInput(0x87, 0x76, 0 if down else 2, 0, 0)
    win.user32.SendInput(1, event, win.ctypes.sizeof(win.Input))


before = win.cursor()
options, client = Options(HOME / "host"), Options(HOME / "client")
wanted[options["id"]] = [(s.name, s.left, s.top, s.width, s.height, s.primary) for s in real_monitors("x")]
host = Hosting(options, None, 0)
joined = make_joining(client, None)
try:
    from modules.ui.cover import Cover
    cover = Cover()
    host.parked.connect(lambda on: cover.put(*host.windows.parked) if on else cover.hide())
    check("Windows lets it use the hooks", host.works)
    joined.join("127.0.0.1", host.port, options["code"])
    wait(lambda: joined.connected and len(host.names) == 2)
    there = next(s for s in host.screens if s.pc == joined.id)
    last = max((s for s in host.screens if s.pc == host.id), key=lambda s: s.right)
    host.move_screen(there.key, last.right, last.y)

    hands, wrong = Hands(), 0
    left, top, width, height = win.desktop()
    for part in range(1, 20):
        x, y = last.left + last.width * part // 20, last.top + last.height * part // 20
        hands.handle({"type": "move", "x": x, "y": y})
        wrong += not wait(lambda: win.cursor() == (x, y), 0.2)
    check("a client puts the pointer on the exact pixel", not wrong)

    win.user32.SetCursorPos(last.left + last.width - 3, last.top + 200)
    pause(0.05)
    sent.clear()
    for _ in range(4):
        move(20, 0)
        pause(0.02)
    check("over the edge to the other PC", wait(lambda: host.pointer.away is not None and sent, 1))
    pause(0.1)
    check("the own pointer is parked", win.cursor() == host.windows.parked and cover.isVisible())
    sent.clear()
    x = host.pointer.x
    for _ in range(10):
        move(10, 5)
        pause(0.01)
    check("it moves there and stays here", host.pointer.x > x + 40 and win.cursor() == host.windows.parked and len(sent) > 3)
    sent.clear()
    press(True)
    press(False)
    check("keys go there", wait(lambda: [event[0] for event in sent] == ["key", "key"], 1))
    check("and not here", not win.user32.GetAsyncKeyState(0x87) & 0x8000)
    for _ in range(60):
        move(-60, 0)
        pause(0.005)
        if not host.pointer.away:
            break
    check("and back over the edge", host.pointer.away is None and wait(lambda: not cover.isVisible(), 1))
    here = win.cursor()
    check("near the edge it came from", here[0] > last.left + last.width - 200)
    move(-30, 0)
    pause(0.05)
    check("the pointer is free again", win.cursor()[0] < here[0])
finally:
    host.close()
    joined.close()
    win.user32.SetCursorPos(*before)
finish()
