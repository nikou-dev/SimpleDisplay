"""The screens of this PC, and small pictures of what is on them."""
import ctypes
import re
import threading
from ctypes import wintypes

from PySide6.QtCore import QBuffer, QIODevice, QObject, Signal
from PySide6.QtGui import QImage

from modules.core.layout import Screen

user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
PICTURE = 480  # the longest side, in pixels
QUALITY = 72
EVERY = 1.0  # seconds
SRCCOPY, HALFTONE = 0x00CC0020, 4


class MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
                ("colors", wintypes.DWORD * 3)]


MONITOR = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.c_void_p, wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = wintypes.HDC, ctypes.c_void_p, MONITOR, wintypes.LPARAM
user32.GetMonitorInfoW.argtypes = wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)
user32.GetDC.argtypes, user32.GetDC.restype = (wintypes.HWND,), wintypes.HDC
user32.ReleaseDC.argtypes = wintypes.HWND, wintypes.HDC
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = (wintypes.HDC,), wintypes.HDC
gdi32.CreateDIBSection.argtypes = (wintypes.HDC, ctypes.POINTER(BitmapInfo), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD)
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = (wintypes.HDC, wintypes.HGDIOBJ), wintypes.HGDIOBJ
gdi32.SetStretchBltMode.argtypes = wintypes.HDC, ctypes.c_int
gdi32.SetBrushOrgEx.argtypes = wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p
gdi32.StretchBlt.argtypes = (wintypes.HDC, *(ctypes.c_int,) * 4, wintypes.HDC, *(ctypes.c_int,) * 4, wintypes.DWORD)
gdi32.DeleteObject.argtypes = wintypes.HGDIOBJ,
gdi32.DeleteDC.argtypes = wintypes.HDC,


def monitors(pc):
    """The screens of this PC in real pixels, numbered like in Windows."""
    found = []

    def add(handle, *_):
        info = MonitorInfo(cbSize=ctypes.sizeof(MonitorInfo))
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            area = info.rcMonitor
            number = re.search(r"\d+$", info.szDevice)
            found.append(Screen(pc, info.szDevice, number[0] if number else str(len(found) + 1), area.left, area.top,
                                area.right - area.left, area.bottom - area.top, bool(info.dwFlags & 1)))
        return True

    user32.EnumDisplayMonitors(None, None, MONITOR(add), 0)
    return sorted(found, key=lambda screen: (len(screen.id), screen.id))


def take_picture(screen):
    """A small JPEG of the screen, or nothing, for example while the PC is locked."""
    scale = min(1, PICTURE / max(screen.width, screen.height))
    width, height = max(1, round(screen.width * scale)), max(1, round(screen.height * scale))
    source = user32.GetDC(None)
    target = gdi32.CreateCompatibleDC(source)
    info = BitmapInfo(biSize=40, biWidth=width, biHeight=-height, biPlanes=1, biBitCount=32)
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(target, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
    try:
        if not bitmap:
            return b""
        before = gdi32.SelectObject(target, bitmap)
        gdi32.SetStretchBltMode(target, HALFTONE)
        gdi32.SetBrushOrgEx(target, 0, 0, None)
        fine = gdi32.StretchBlt(target, 0, 0, width, height,
                                source, screen.left, screen.top, screen.width, screen.height, SRCCOPY)
        gdi32.GdiFlush()
        raw = ctypes.string_at(bits, width * height * 4) if fine else b""
        gdi32.SelectObject(target, before)
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(target)
        user32.ReleaseDC(None, source)
    if not raw:
        return b""
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    QImage(raw, width, height, width * 4, QImage.Format_RGB32).save(buffer, "JPG", QUALITY)
    return bytes(buffer.data().data())


class Camera(QObject):
    """Takes the pictures in its own thread, and only while somebody looks at them."""
    taken = Signal(str, bytes)  # id of the screen, JPEG

    def __init__(self, parent=None):
        super().__init__(parent)
        self.screens = []
        self.last = {}
        self.on, self.over = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def look(self, on):
        if on and not self.on.is_set():
            self.last = {}  # whoever looks now has seen nothing yet
            self.on.set()
        elif not on:
            self.on.clear()

    def run(self):
        while not self.over.is_set():
            self.on.wait()
            last = self.last
            for screen in list(self.screens):
                if self.over.is_set() or not self.on.is_set():
                    break
                picture = take_picture(screen)
                if picture and picture != last.get(screen.id):
                    last[screen.id] = picture
                    self.taken.emit(screen.id, picture)
            self.over.wait(EVERY)

    def close(self):
        self.over.set()
        self.on.set()
        self.thread.join(3)
