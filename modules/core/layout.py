"""Where the screens are next to each other. Only numbers here: nothing in this file touches Windows.

Everything is in real pixels. A screen has two places: where Windows has it on its own PC (left, top), and
where it is on the layout that all PCs share (x, y).
"""
from dataclasses import dataclass, replace

LONG = 7600  # pixels in a row, about four screens
SIDES = ("right", "left", "bottom", "top")


@dataclass(frozen=True)
class Screen:
    pc: str
    id: str
    name: str
    left: int
    top: int
    width: int
    height: int
    primary: bool = False
    x: int = 0
    y: int = 0

    @property
    def key(self):
        return self.pc, self.id

    @property
    def right(self):
        return self.x + self.width

    @property
    def bottom(self):
        return self.y + self.height

    def at(self, x, y):
        return replace(self, x=round(x), y=round(y))

    def has(self, x, y):
        return self.x <= x < self.right and self.y <= y < self.bottom

    def has_real(self, x, y):
        return self.left <= x < self.left + self.width and self.top <= y < self.top + self.height

    def real(self, x, y):
        """A place on the layout, in the pixels of its own PC."""
        return x - self.x + self.left, y - self.y + self.top

    def overlaps(self, other):
        return self.x < other.right and other.x < self.right and self.y < other.bottom and other.y < self.bottom


def clamp(value, low, high):
    return max(low, min(value, high))


# Moving the pointer

def neighbour(screens, screen, side, x, y):
    """The nearest screen on this side that is level with the pointer, also when there is a gap in between."""
    best = None
    for other in screens:
        if other.key == screen.key:
            continue
        level = other.y <= y < other.bottom if side in ("left", "right") else other.x <= x < other.right
        gap = {"right": other.x - screen.right, "left": screen.x - other.right,
               "bottom": other.y - screen.bottom, "top": screen.y - other.bottom}[side]
        if level and gap >= 0 and (best is None or gap < best[0]):
            best = gap, other
    return best and best[1]


def travel(screens, screen, x, y, only_pc=None):
    """The pointer is on a screen and wants to go to x, y: the screen and the place where it ends up."""
    if screen.has(x, y):
        return screen, x, y
    inside_x, inside_y = clamp(x, screen.x, screen.right - 1), clamp(y, screen.y, screen.bottom - 1)
    past = {"right": x - screen.right + 1, "left": screen.x - x, "bottom": y - screen.bottom + 1, "top": screen.y - y}
    for side in sorted(SIDES, key=past.get, reverse=True):
        step = past[side] - 1
        if step < 0:
            break
        other = neighbour(screens, screen, side, inside_x, inside_y)
        if not other or only_pc is not None and other.pc != only_pc:
            continue
        # It goes on from the edge, so a gap takes no time to cross.
        if side == "right":
            x, y = other.x + step, inside_y
        elif side == "left":
            x, y = other.right - 1 - step, inside_y
        elif side == "bottom":
            x, y = inside_x, other.y + step
        else:
            x, y = inside_x, other.bottom - 1 - step
        return other, clamp(x, other.x, other.right - 1), clamp(y, other.y, other.bottom - 1)
    return screen, inside_x, inside_y


# Arranging the screens

def snap(screen, others, reach):
    """The screen with its edges on those of screens that are really close, and the lines to show for it."""
    def best(options):
        close = [option for option in options if abs(option) <= reach]
        return min(close, key=abs) if close else None

    def beside(first, last, other_first, other_last):
        return first <= other_last + reach and other_first <= last + reach

    # First edge against edge, then in line with a screen that it touches after that.
    shift_x = best([shift for other in others if beside(screen.y, screen.bottom, other.y, other.bottom)
                    for shift in (other.right - screen.x, other.x - screen.right)])
    shift_y = best([shift for other in others if beside(screen.x, screen.right, other.x, other.right)
                    for shift in (other.bottom - screen.y, other.y - screen.bottom)])
    moved = screen.at(screen.x + (shift_x or 0), screen.y + (shift_y or 0))
    if shift_y is None:
        shift = best([shift for other in others if moved.x in (other.right, other.x - screen.width)
                      for shift in (other.y - moved.y, other.bottom - moved.bottom)])
        moved = moved.at(moved.x, moved.y + (shift or 0))
    if shift_x is None:
        shift = best([shift for other in others if moved.y in (other.bottom, other.y - screen.height)
                      for shift in (other.x - moved.x, other.right - moved.right)])
        moved = moved.at(moved.x + (shift or 0), moved.y)

    lines = []
    for other in others:
        top, bottom = min(moved.y, other.y), max(moved.bottom, other.bottom)
        left, right = min(moved.x, other.x), max(moved.right, other.right)
        touching = (moved.x in (other.right, other.x - moved.width) and beside(moved.y, moved.bottom, other.y, other.bottom)
                    or moved.y in (other.bottom, other.y - moved.height)
                    and beside(moved.x, moved.right, other.x, other.right))
        if touching:
            lines += [(x, top, x, bottom) for x in {moved.x, moved.right} & {other.x, other.right}]
            lines += [(left, y, right, y) for y in {moved.y, moved.bottom} & {other.y, other.bottom}]
    return moved, lines


def settle(screen, others):
    """The nearest place where it lies on no other screen."""
    if not any(screen.overlaps(other) for other in others):
        return screen
    xs = {screen.x, *(x for other in others for x in (other.right, other.x - screen.width))}
    ys = {screen.y, *(y for other in others for y in (other.bottom, other.y - screen.height))}
    places = sorted(((x - screen.x) ** 2 + (y - screen.y) ** 2, x, y) for x in xs for y in ys)
    for _, x, y in places:
        moved = screen.at(x, y)
        if not any(moved.overlaps(other) for other in others):
            return moved
    return screen


def arrange(screens, places):
    """Puts the screens on the layout. places has what is known: {pc: {screen: [x, y]}}. New ones are added to it.

    A new PC comes to the right of the last one, with its screens like Windows has them. When that row is long,
    the next one starts below everything.
    """
    done = []
    for pc in dict.fromkeys(screen.pc for screen in screens):
        own = [screen for screen in screens if screen.pc == pc]
        known = places.setdefault(pc, {})
        anchor = next((screen for screen in own if screen.id in known), None)
        if anchor:
            shift = known[anchor.id][0] - anchor.left, known[anchor.id][1] - anchor.top
        elif done:
            row = [screen for screen in done if screen.bottom == max(other.bottom for other in done)]
            low = [screen for screen in done if screen.bottom > min(other.y for other in row)]
            last, first = max(low, key=lambda screen: screen.right), min(done, key=lambda screen: screen.x)
            if last.right - first.x < LONG:
                x, y = last.right, last.y
            else:
                x, y = first.x, max(screen.bottom for screen in done)
            shift = x - min(screen.left for screen in own), y - min(screen.top for screen in own)
        else:
            shift = 0, 0
        for screen in own:
            place = known.get(screen.id) or (screen.left + shift[0], screen.top + shift[1])
            moved = settle(screen.at(*place), done)
            if screen.id not in known:
                known[screen.id] = [moved.x, moved.y]
            done.append(moved)
    return done
