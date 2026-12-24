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

def shifted(group, dx, dy):
    return [screen.at(screen.x + dx, screen.y + dy) for screen in group]


def snap(group, others, reach):
    """The screens that move together, with an edge on that of a screen that is really close, and the lines to
    show for it."""
    pairs = [(screen, other) for screen in range(len(group)) for other in others]

    def best(options):
        close = [option for option in options if abs(option) <= reach]
        return min(close, key=abs) if close else None

    def level(screen, other):
        return screen.y <= other.bottom + reach and other.y <= screen.bottom + reach

    def above(screen, other):
        return screen.x <= other.right + reach and other.x <= screen.right + reach

    def side_by_side(screen, other):
        return screen.x in (other.right, other.x - screen.width) and level(screen, other)

    def stacked(screen, other):
        return screen.y in (other.bottom, other.y - screen.height) and above(screen, other)

    # First edge against edge, then in line with a screen that it touches after that.
    shift_x = best([shift for i, other in pairs if level(group[i], other)
                    for shift in (other.right - group[i].x, other.x - group[i].right)])
    shift_y = best([shift for i, other in pairs if above(group[i], other)
                    for shift in (other.bottom - group[i].y, other.y - group[i].bottom)])
    moved = shifted(group, shift_x or 0, shift_y or 0)
    if shift_y is None:
        moved = shifted(moved, 0, best([shift for i, other in pairs if side_by_side(moved[i], other)
                                        for shift in (other.y - moved[i].y, other.bottom - moved[i].bottom)]) or 0)
    if shift_x is None:
        moved = shifted(moved, best([shift for i, other in pairs if stacked(moved[i], other)
                                     for shift in (other.x - moved[i].x, other.right - moved[i].right)]) or 0, 0)

    lines = set()
    for i, other in pairs:
        screen = moved[i]
        if side_by_side(screen, other) or stacked(screen, other):
            top, bottom = min(screen.y, other.y), max(screen.bottom, other.bottom)
            left, right = min(screen.x, other.x), max(screen.right, other.right)
            lines |= {(x, top, x, bottom) for x in {screen.x, screen.right} & {other.x, other.right}}
            lines |= {(left, y, right, y) for y in {screen.y, screen.bottom} & {other.y, other.bottom}}
    return moved, sorted(lines)


def settle(group, others):
    """The nearest place where none of these screens lies on another one. They stay together."""
    def free(dx, dy):
        return not any(screen.x + dx < other.right and other.x < screen.right + dx
                       and screen.y + dy < other.bottom and other.y < screen.bottom + dy
                       for screen in group for other in others)

    if free(0, 0):
        return list(group)
    xs = {0, *(x for screen in group for other in others for x in (other.right - screen.x, other.x - screen.right))}
    ys = {0, *(y for screen in group for other in others for y in (other.bottom - screen.y, other.y - screen.bottom))}
    best, place = float("inf"), (0, 0)
    for dx in sorted(xs, key=abs):
        if dx * dx >= best:
            break
        for dy in sorted(ys, key=abs):
            if dx * dx + dy * dy >= best:
                break
            if free(dx, dy):
                best, place = dx * dx + dy * dy, (dx, dy)
                break
    return shifted(group, *place)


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
            moved = settle([screen.at(*place)], done)[0]
            if screen.id not in known:
                known[screen.id] = [moved.x, moved.y]
            done.append(moved)
    return done
