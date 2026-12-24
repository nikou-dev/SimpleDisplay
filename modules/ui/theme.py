"""Light and dark: the choices, the colors and the icons."""
import ctypes
import re
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPixmap

ICONS = Path(__file__).resolve().parent.parent / "assets" / "icons"
THEMES = {"System": Qt.ColorScheme.Unknown, "Light": Qt.ColorScheme.Light, "Dark": Qt.ColorScheme.Dark}
COLORS = {  # dark, light
    "title bar": ("#161616", "#e2e2e6"),  # a bit darker than the window
    "icon": ("#e4e4ec", "#2c2c36"),
    "accent": ("#ffd54a", "#eba400"),  # what is selected or switched on
    "dim": ("#6c6c78", "#a4a4b0"),
    "faint text": ("#8a8a96", "#666672"),
    "hover": ("#34343f", "#dadae2"),
    "pressed": ("#454552", "#c6c6d0"),
    "button": ("#2a2a33", "#e2e2e9"),
    "card": ("#28282f", "#ffffff"),
    "card edge": ("#36363f", "#dfdfe6"),
    "field": ("#1b1b20", "#f1f1f5"),
    "good": ("#4fd1b5", "#128a72"),  # connected, live
    "screen": ("#3a3a45", "#d3d3dc"),  # a screen without a picture
    "map": ("#1f1f25", "#ececf1"),  # behind the screens
    "dot": ("#33333d", "#d2d2db"),
    "lit": ("#ffc21a", "#ffc21a"),  # the screen with the pointer, and the main button
    "lit hover": ("#ffd054", "#ffcf4d"),
    "lit text": ("#17171d", "#17171d"),
}
PCS = ("#5b9dff", "#3fc7a8", "#b987ff", "#ff8a5c", "#ee74b0", "#86c440", "#3dbbe8", "#f06262", "#a8955e", "#8f98f5")


def set_theme(name):
    QGuiApplication.styleHints().setColorScheme(THEMES[name])


def is_light():
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light


def tint_title_bar(window):
    """For a window that is shown. Windows 10 ignores this."""
    handle = window.windowHandle()  # winId() of the widget would make it a native one
    if not handle or sys.platform != "win32":
        return
    red, green, blue, _ = color("title bar").getRgb()
    value = ctypes.c_int(red | green << 8 | blue << 16)
    DWMWA_CAPTION_COLOR = 35
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(handle.winId())), DWMWA_CAPTION_COLOR, ctypes.byref(value), 4)


def color(name):
    return QColor(COLORS[name][is_light()])


def pc_color(number):
    """Each PC has its own color, the same one on all PCs."""
    return QColor(PCS[number % len(PCS)])


def styled(sheet):
    """A style sheet with color names like {hover} filled in."""
    return re.sub(r"{([a-z ]+)}", lambda match: color(match[1]).name(), sheet)


def icon(name, on=False):
    """on: in the color of things that are switched on."""
    return load_icon(name, on, is_light())


@lru_cache
def load_icon(name, on, light):
    """The icon files have the dark colors."""
    svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    if on:
        svg = svg.replace(COLORS["icon"][0], COLORS["accent"][0])
    if light:
        for part in ("icon", "accent"):
            svg = svg.replace(*COLORS[part])
    result = QIcon()
    for size in (20, 25, 30, 40, 60):  # for the usual display scales
        picture = QPixmap()
        picture.loadFromData(svg.replace("<svg", f'<svg width="{size}" height="{size}"', 1).encode(), "SVG")
        result.addPixmap(picture)
    return result
