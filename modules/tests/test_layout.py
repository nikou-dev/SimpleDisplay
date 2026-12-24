"""python -m modules.tests.test_layout   (needs no window and touches nothing)"""
import random
import sys

from modules.core.layout import Screen, arrange, settle as settle_group, snap as snap_group, travel
from modules.core.pointer import REPEAT, Pointer

failed = 0


def check(name, fine):
    global failed
    print("ok  " if fine else "FAIL", name)
    failed += not fine


def screen(pc, x, y, width=1920, height=1080, id="1", left=0, top=0):
    return Screen(pc, id, id, left, top, width, height, True, x, y)


def snap(moving, others, reach):
    group, lines = snap_group([moving], others, reach)
    return group[0], lines


def settle(moving, others):
    return settle_group([moving], others)[0]


# Moving over the layout
a, b = screen("a", 0, 0), screen("b", 1920, 200)
check("inside, nothing changes", travel([a, b], a, 5, 6) == (a, 5, 6))
check("over a touching edge", travel([a, b], a, 1923, 500) == (b, 1923, 500))
check("and back", travel([a, b], b, 1919, 500) == (a, 1919, 500))
check("not where the other screen isn't", travel([a, b], a, 1925, 100) == (a, 1919, 100))
far = screen("b", 5000, 0)
check("over a gap, without losing time", travel([a, far], a, 1922, 40) == (far, 5002, 40))
check("and back over the gap", travel([a, far], far, 4999, 40) == (a, 1919, 40))
c = screen("c", 2500, 0, 800, 600)
check("the nearest one behind a gap", travel([a, far, c], a, 1920, 40)[0] == c)
check("up and down too", travel([a, screen("d", 100, -1200)], a, 300, -1) == (screen("d", 100, -1200), 300, -121))
check("held to its PC with a button down", travel([a, b], a, 1990, 500, "a") == (a, 1919, 500))
check("a corner tries both edges", travel([a, screen("e", 0, 1080)], a, 1950, 1085)[0].pc == "e")
check("a very fast move stays on the next screen", travel([a, b], a, 99999, 500) == (b, 3839, 500))

# Snapping
check("snaps edge to edge", (snap(screen("b", 1931, 300), [a], 20)[0].x, snap(screen("b", 1931, 300), [a], 20)[0].y)
      == (1920, 300))
check("only when really close", snap(screen("b", 1945, 300), [a], 20)[0] == screen("b", 1945, 300))
check("lines up the tops too", snap(screen("b", 1931, 12), [a], 20)[0] == screen("b", 1920, 0))
check("lines up the bottoms too", snap(screen("b", 1931, 370, 1280, 720), [a], 20)[0].y == 360)
check("not with a screen far above", snap(screen("b", 1931, 3000), [a], 20)[0] == screen("b", 1931, 3000))
check("shows lines when it snaps", bool(snap(screen("b", 1931, 12), [a], 20)[1])
      and not snap(screen("b", 2100, 300), [a], 20)[1])

# No screen on another one
check("settles next to what it lies on", settle(screen("b", 1700, 30), [a]) == screen("b", 1920, 30))
random.seed(4)
good = True
for _ in range(60):
    done = []
    for i in range(12):
        new = settle(screen(str(i), random.randrange(6000), random.randrange(4000),
                            random.choice((1280, 1920, 3840)), random.choice((800, 1080, 2160))), done)
        good &= not any(new.overlaps(other) for other in done)
        done.append(new)
check("never leaves two on each other", good)

# Several at once
pair = [screen("b", 1931, 12), screen("c", 3851, 12)]
check("a group snaps together", snap_group(pair, [a], 20)[0] == [screen("b", 1920, 0), screen("c", 3840, 0)])
check("also with the edge of the last one", snap_group([screen("b", -3851, 4), screen("c", -1931, 4)], [a], 20)[0]
      == [screen("b", -3840, 0), screen("c", -1920, 0)])
moved = settle_group([screen("b", 1500, 100), screen("c", 3420, 100)], [a])
check("a group moves off together", moved == [screen("b", 1920, 100), screen("c", 3840, 100)])

places = {}
two = [screen("a", 0, 0), Screen("a", "2", "2", -1920, 0, 1920, 1080), Screen("b", "1", "1", 0, 0, 1280, 720)]
first = arrange(two, places)
check("a new PC comes to the right", [(s.x, s.y) for s in first] == [(0, 0), (-1920, 0), (1920, 0)])
places["b"]["1"] = [-3200, 50]
check("a known PC goes where it was", arrange(two, places)[2].x == -3200)
check("also when it was away", len(arrange(two[:2], places)) == 2 and arrange(two, places)[2].x == -3200)


# Who gets the mouse and the keyboard
class Windows:
    confined = False

    def __init__(self):
        self.puts = []

    def put(self, x, y):
        self.puts.append((x, y))

    def park(self):
        self.puts.append("park")

    def is_confined(self):
        return self.confined


said = []
windows = Windows()
pointer = Pointer("a", windows, lambda pc, message: said.append((pc, *message.values())))
b = screen("b", 1920, 0, left=-1920)  # this PC has it left of its main screen
pointer.set_screens([a, b])


def new():
    result = said[:]
    said.clear()
    return result


check("moves at home are left alone", not pointer.on_move((5, 5), (9, 9)) and not new())
check("the edge leads to the other PC", pointer.on_move((1919, 500), (1922, 500)) and windows.puts == ["park"]
      and new() == [("b", "enter"), ("b", "move", -1918, 500)])
check("moves go there", pointer.on_move((960, 540), (970, 530)) and new() == [("b", "move", -1908, 490)])
check("clicks, scrolling and keys too", pointer.on_button("left", True) and pointer.on_button("left", False)
      and pointer.on_wheel(-120, False) and pointer.on_key(65, 30, False, True)
      and new() == [("b", "button", "left", True), ("b", "button", "left", False), ("b", "wheel", -120, False),
                    ("b", "key", 65, 30, False, True)])
check("back home", pointer.on_move((960, 540), (900, 540)) and pointer.away is None and windows.puts[-1] == (1872, 490)
      and new() == [("b", "leave")])
check("a key goes up where it went down", pointer.on_key(65, 30, False, False) and new() == [("b", "key", 65, 30, False, False)])
check("keys at home are left alone", not pointer.on_key(66, 48, False, True) and not new())
pointer.on_move((1919, 500), (1922, 500))
check("also the other way around", not pointer.on_key(66, 48, False, False) and [m[1] for m in new()] == ["enter", "move"])
pointer.on_button("left", True)
pointer.on_move((960, 540), (100, 540))
check("dragging stays on that PC", pointer.away == b and pointer.x == 1920)
pointer.on_button("left", False)
new()
pointer.set_screens([a])
check("a PC that is gone gives the pointer back", pointer.away is None and windows.puts[-1] == (1919, 500)
      and new() == [("b", "release")])
pointer.set_screens([a, b])
pointer.on_button("left", True)
check("dragging at home doesn't leave", not pointer.on_move((1919, 500), (1925, 500)) and pointer.away is None)
pointer.on_button("left", False)
windows.confined = True
check("a game that keeps the pointer is respected", not pointer.on_move((1919, 500), (1925, 500)))
windows.confined = False
pointer.pause(True)
check("paused: it stays", not pointer.on_move((1919, 500), (1925, 500)))
pointer.pause(False)
pointer.on_key(0x5B, 0x5B, True, True)
pointer.held[0x5B, 0x5B, True] = "a", -REPEAT - 1  # Windows + L: the lock screen kept the key that came up
pointer.on_move((1919, 500), (1922, 500))
check("a key that got lost doesn't stay behind", pointer.on_key(0x5B, 0x5B, True, True))
pointer.forget()
check("the lock screen gets the pointer back", pointer.away is None and not pointer.held)

# Speed
pointer.set_screens([a, b])
pointer.speeds = {"b": 0.5}
pointer.on_move((1919, 500), (1922, 500))
new()
for _ in range(5):
    pointer.on_move((960, 540), (961, 540))
check("half as fast, without losing parts of pixels", pointer.x == 1924)
pointer.speeds = {"b": 2}
pointer.on_move((960, 540), (970, 545))
check("twice as fast", pointer.x in (1944, 1945) and pointer.y == 510)
pointer.come_home()

# The host with two screens that are the other way around on the layout
left, right = Screen("a", "1", "1", 0, 0, 1000, 1000, True, 1000, 0), Screen("a", "2", "2", 1000, 0, 1000, 1000, False, 0, 0)
pointer.set_screens([left, right])
check("its own screens follow the layout too", pointer.on_move((3, 500), (-2, 500)) and windows.puts[-1] == (1998, 500))
check("and not what Windows thinks", pointer.on_move((999, 500), (1003, 500)) and windows.puts[-1] == (999, 500))
print("FAILED:" if failed else "All fine.", failed or "")
sys.exit(bool(failed))
