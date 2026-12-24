"""python -m modules.tests.test_app [folder for pictures]

Runs real windows, a host and a client, with real connections on this PC only. What would reach the mouse, the
keyboard or the clipboard is only written down.
"""
import threading
import time

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from modules.tests.fakes import (HOME, HOST_SCREENS, check, finish, make_joining, pause, real_monitors, real_picture,
                                 sent, session, shot, start_host, wait, wanted)
from modules.core.options import Options
from modules.ui.parts import SpeedSlider
from modules.ui.theme import set_theme
from modules.ui.window import Window

check("sees the screens of this PC", bool(real_monitors("x")) and all(s.width > 0 for s in real_monitors("x")))
started = time.perf_counter()
picture = real_picture(real_monitors("x")[0])
check(f"takes a picture of one ({len(picture) // 1024} KB, {(time.perf_counter() - started) * 1000:.0f} ms)",
      picture[:2] == b"\xff\xd8")

set_theme("Dark")
options = Options(HOME / "host")
wanted[options["id"]] = HOST_SCREENS
window = start_host(options)
window.resize(1120, 740)
shot("start-dark", window)
window.start_page.choices[0].click()
host = window.session
check("hosts", host.port and window.pages.currentWidget() is window.board and len(host.screens) == 2)
check("the options are saved", Options(HOME / "host")["role"] == "host")

client_options = Options(HOME / "client")
other = Window(client_options, joining=make_joining)
other.show_quietly()
other.start_page.choices[1].click()
joined = other.session
page = other.join_page
check("finds the host by itself", wait(lambda: page.hosts))
check("and picks it when it is the only one", page.address.text() == f"127.0.0.1:{host.port}")
shot("join-dark", other)

code = options["code"]
page.code.setText("000000" if code != "000000" else "111111")
page.connect_button.click()
check("a wrong code is refused", wait(lambda: "not right" in page.status.text()) and len(host.names) == 1)
page.code.setText(f"{code[:3]} {code[3:]}")
page.connect_button.click()
check("the right code connects", wait(lambda: joined.connected and other.pages.currentWidget() is other.board))
if not joined.connected:
    finish()
check("the host sees it", len(host.names) == 2 and len(host.screens) == 3)
check("the client gets the layout", wait(lambda: len(joined.screens) == 3)
      and [(s.key, s.x, s.y) for s in joined.screens] == [(s.key, s.x, s.y) for s in host.screens])
check("both show pictures of all screens", wait(lambda: len(window.board.map.pictures) == 3
                                               and len(other.board.map.pictures) == 3))
check("the client can't arrange the screens", not other.board.map.editable)

# The pointer
client_id = joined.id
sent.clear()
pointer = host.pointer
edge = 4479  # the right edge of the second screen
began = time.perf_counter()
pointer.on_move((edge, 700), (edge + 5, 700))
wait(lambda: sent)
check(f"the pointer comes over ({(time.perf_counter() - began) * 1000:.1f} ms)", sent and sent[0][4] & 0x8000)
check("the pointer of the host is hidden", window.cover.isVisible())
check("the client shows where it is", wait(lambda: other.board.map.active == (client_id, "D1")))
sent.clear()
hook = threading.Thread(target=lambda: [pointer.on_move((960, 540), (961, 540)) for _ in range(500)])
hook.start()  # like the real one
hook.join()
pause(0.2)
check(f"many moves become few ({len(sent)})", 0 < len(sent) < 100)
sent.clear()
pointer.on_key(65, 30, False, True)
pointer.on_button("left", True)
pointer.on_wheel(120, False)
wait(lambda: len(sent) == 3)
check("keys, clicks and scrolling come over", sent == [("key", 65, 30, 8), ("mouse", 0, 0, 0, 2), ("mouse", 0, 0, 120, 0x800)])
shot("host-dark", window)
shot("client-dark", other)

sent.clear()
joined.hands.handle({"type": "key", "vk": "x", "scan": None})
joined.hands.handle({"type": "move", "x": 1e99, "y": []})
joined.hands.handle({"type": "button", "button": []})
check("junk does nothing", not sent)

# The clipboard
host.board.copied.emit("héllo\n😀")
check("copied text goes to the client", wait(lambda: joined.board.got == ["héllo\n😀"]))
joined.board.copied.emit("back")
check("and back", wait(lambda: host.board.got == ["back"]))

# Dragging screens
window.board.map.fit(False)
view = window.board.map


def drag(key, to, ctrl=False, drop=True):
    """to: where its corner should go on the layout."""
    screen = next(s for s in view.screens if s.key == key)
    area = view.area(screen)
    begin = area.center()
    scale = view.view[0]
    end = begin + QPointF((to[0] - screen.x) * scale, (to[1] - screen.y) * scale)
    keys = Qt.ControlModifier if ctrl else Qt.NoModifier

    def send(kind, point, button, buttons):
        QApplication.sendEvent(view, QMouseEvent(kind, point, QPointF(view.mapToGlobal(QPoint(0, 0))) + point,
                                                 button, buttons, keys))
    send(QMouseEvent.Type.MouseButtonPress, begin, Qt.LeftButton, Qt.LeftButton)
    send(QMouseEvent.Type.MouseMove, end, Qt.NoButton, Qt.LeftButton)
    if drop:
        send(QMouseEvent.Type.MouseButtonRelease, end, Qt.LeftButton, Qt.NoButton)
        pause(0.3)
    return next(s for s in host.screens if s.key == key)


pointer.on_button("left", False)
pointer.come_home()
key = client_id, "D1"
moved = drag(key, (-2000, 200))
check("without Ctrl it goes where it is put", abs(moved.x + 2000) < 15 and moved.x != -1920 and abs(moved.y - 200) < 15)
check("the client hears about it", wait(lambda: any(s.key == key and s.x == moved.x for s in joined.screens)))
near = 5 / view.view[0]
moved = drag(key, (-1920 - near, 200 + near * 6), True)
check("with Ctrl it snaps", moved.x == -1920 and moved.y != 0)
near = 25 / view.view[0]
moved = drag(key, (-1920 - near, 300), True)
check("but only when it is really close", moved.x != -1920)
drag(key, (300, 1500), True, False)
near = 5 / view.view[0]
shot("drag-snap", window)
view.stop_drag()
drag(key, (900, 900), False, False)
shot("drag-over", window)
view.stop_drag()
moved = drag(key, (900, 900))
check("dropped on another screen it moves off", not any(moved.overlaps(s) for s in host.screens if s.key != key))
check("the place is saved", Options(HOME / "host")["places"][client_id]["D1"] == [moved.x, moved.y])
window.board.tidy.click()
check("lining up brings it back", next(s for s in host.screens if s.key == key).x == 4480)

# Several screens at once


def mouse(kind, point, buttons=Qt.LeftButton, keys=Qt.NoModifier):
    kinds = {"press": QMouseEvent.Type.MouseButtonPress, "move": QMouseEvent.Type.MouseMove,
             "release": QMouseEvent.Type.MouseButtonRelease}
    QApplication.sendEvent(view, QMouseEvent(kinds[kind], point, view.mapToGlobal(point), Qt.LeftButton, buttons, keys))


def middle(key):
    return view.area(next(s for s in view.screens if s.key == key)).center()


pause(0.3)
second, third = (host.id, "D2"), key
view.select(())
for name in (second, third):
    mouse("press", middle(name), keys=Qt.ControlModifier)
    mouse("release", middle(name), keys=Qt.ControlModifier)
check("Ctrl+click selects several", view.selected == {second, third})
before = {s.key: (s.x, s.y) for s in host.screens}
start = middle(third)
mouse("press", start)
mouse("move", start + QPointF(20, 60))
mouse("release", start + QPointF(20, 60))
after = {s.key: (s.x, s.y) for s in host.screens}
steps = {(after[name][0] - before[name][0], after[name][1] - before[name][1]) for name in (second, third)}
check("they move together", len(steps) == 1 and steps != {(0, 0)} and after[host.id, "D1"] == before[host.id, "D1"])
pause(0.3)
mouse("press", QPointF(3, 3))
check("a click on nothing selects nothing", not view.selected)
mouse("move", QPointF(view.width() - 4, view.height() - 4))
check("dragging over empty space selects what it touches", len(view.selected) == 3)
shot("select", window)
mouse("release", QPointF(view.width() - 4, view.height() - 4))
view.select(())
window.board.tidy.click()

# Speed
slider = window.board.findChild(SpeedSlider)
slider.setValue(20)
check("the speed of a client is set and saved", pointer.speeds[client_id] == 2
      and Options(HOME / "host")["speeds"] == {client_id: 20})
slider.setValue(10)

# The pointer of the client
session.IDLE = 0.4
pointer.on_move((edge, 700), (edge + 5, 700))
check("the client shows its pointer when it is there", wait(lambda: joined.is_here) and not other.cover.isVisible())
pointer.come_home()
check("and hides it when it isn't", wait(lambda: other.cover.isVisible(), 1))
session.cursor = lambda: (720, 610)
check("its own mouse brings it back", wait(lambda: not other.cover.isVisible(), 1))
check("until that is quiet again", wait(lambda: other.cover.isVisible(), 2))
sent.clear()
other.cover.pressed.emit("left")
check("a click there still gets through", not other.cover.isVisible() and [event[4] for event in sent] in ([2], [8]))

# Other resolution on the client
wanted[client_id] = (("1", 0, 0, 3840, 2160, True), ("2", -1080, 0, 1080, 1920, False))
joined.check_monitors()
check("a new resolution and screen come over", wait(lambda: len(host.screens) == 4)
      and any(s.width == 3840 for s in host.screens))
check("no screens on each other", not any(a.overlaps(b) for a in host.screens for b in host.screens if a is not b))

# Switching the pictures off
client_options["pictures"] = False
joined.apply_options()
check("without its pictures the screens stay empty", wait(lambda: not any(
    pc == client_id for pc, _ in window.board.map.pictures)))
client_options["pictures"] = True
joined.apply_options()

# Losing each other
sent.clear()
where = next(s for s in host.screens if s.key == (client_id, "D2"))
pointer.on_move((edge, 700), (edge + 5, 700))
pointer.on_key(0xA0, 42, False, True)
wait(lambda: len(sent) >= 2)
sent.clear()
host.host.pcs[client_id].link.abort()
check("a lost PC gives the pointer back", wait(lambda: pointer.away is None and not window.cover.isVisible()))
check("and leaves no key down there", wait(lambda: sent == [("key", 0xA0, 42, 2)]))
check("the client comes back by itself", wait(lambda: joined.connected and len(host.names) == 2, 9))

port = host.port
window.close()
check("the client waits for the host", wait(lambda: not joined.connected and other.pages.currentWidget() is page))
check("without a host it shows its pointer", not other.cover.isVisible())
shot("waiting-dark", other)
window = start_host(options, port)
host = window.session
check("it hosts again by itself", host.port == port)
check("and the client comes back", wait(lambda: joined.connected, 12))

window.board.renew_button.click()
host.host.pcs[client_id].link.abort()
check("a new code keeps the old clients out", wait(lambda: "not right" in page.status.text(), 9) and not joined.connected)

other.close()
window.close()
finish()
