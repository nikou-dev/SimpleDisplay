"""Sees the mouse and the keyboard of the host before any program does.

Windows waits for a hook before it goes on, so this has its own thread and does as little as possible.
"""
import ctypes
import threading
from ctypes import wintypes

from modules.core.win import MARK, cursor, desktop, kernel32, user32

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_QUIT, WM_TIMER = 0x0012, 0x0113
MOVE, WHEEL, HWHEEL = 0x0200, 0x020A, 0x020E
BUTTONS = {0x0201: ("left", True), 0x0202: ("left", False), 0x0204: ("right", True), 0x0205: ("right", False),
           0x0207: ("middle", True), 0x0208: ("middle", False), 0x020B: ("x", True), 0x020C: ("x", False)}
KEY_EXTENDED, KEY_UP = 0x01, 0x80
ALTGR_CTRL = 0x21D  # the Ctrl that Windows adds itself when AltGr is pressed
TOUCH, TOUCH_MASK = 0xFF515700, 0xFFFFFF00  # a mouse event that was a finger or a pen
AGAIN = 20000  # milliseconds; Windows silently drops a hook that was too slow, so it is set again


class MouseEvent(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KeyEvent(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = ctypes.c_int, HOOK, wintypes.HINSTANCE, wintypes.DWORD
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.UnhookWindowsHookEx.argtypes = wintypes.HHOOK,
user32.CallNextHookEx.argtypes = wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SetTimer.argtypes = wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p
user32.SetTimer.restype = ctypes.c_size_t
user32.PostThreadMessageW.argtypes = wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
user32.GetMessageW.argtypes = ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
kernel32.GetModuleHandleW.argtypes, kernel32.GetModuleHandleW.restype = (wintypes.LPCWSTR,), wintypes.HMODULE
kernel32.GetCurrentThread.restype = wintypes.HANDLE
kernel32.SetThreadPriority.argtypes = wintypes.HANDLE, ctypes.c_int


class Pointing:
    """What the pointer logic needs from Windows."""

    def __init__(self):
        self.parked = 0, 0

    def put(self, x, y):
        user32.SetCursorPos(x, y)

    def park(self):
        """In the middle of the main screen, far from the edges. The window over it hides it."""
        self.parked = user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2
        user32.SetCursorPos(*self.parked)

    def is_confined(self):
        area = wintypes.RECT()
        user32.GetClipCursor(ctypes.byref(area))
        left, top, width, height = desktop()
        return (area.left > left or area.top > top
                or area.right < left + width or area.bottom < top + height)


class Hooks:
    def __init__(self, pointer):
        self.pointer = pointer
        self.works = False
        self.thread_id = 0
        self.handles = []
        self.procedures = (WH_MOUSE_LL, HOOK(self.mouse)), (WH_KEYBOARD_LL, HOOK(self.keyboard))
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.thread.start()
        self.ready.wait(3)
        return self.works

    def stop(self):
        if self.thread.is_alive():
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self.thread.join(3)

    def run(self):
        self.thread_id = kernel32.GetCurrentThreadId()
        kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 15)  # the pointer comes before everything else
        self.set()
        user32.SetTimer(None, 0, AGAIN, None)
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # from here on, stop() can reach this thread
        self.works = all(self.handles)
        self.ready.set()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_TIMER:
                self.set()
        self.unset()

    def set(self):
        self.unset()
        module = kernel32.GetModuleHandleW(None)
        self.handles = [user32.SetWindowsHookExW(kind, procedure, module, 0) for kind, procedure in self.procedures]

    def unset(self):
        for handle in self.handles:
            if handle:
                user32.UnhookWindowsHookEx(handle)
        self.handles = []

    def mouse(self, code, kind, address):
        try:
            if code == 0 and self.take_mouse(kind, MouseEvent.from_address(address)):
                return 1
        except Exception:  # an error here must never leave the PC without a mouse
            pass
        return user32.CallNextHookEx(None, code, kind, address)

    def take_mouse(self, kind, event):
        if event.dwExtraInfo == MARK or event.dwExtraInfo & TOUCH_MASK == TOUCH:
            return False
        if kind == MOVE:
            return self.pointer.on_move(cursor(), (event.pt.x, event.pt.y))
        high = event.mouseData >> 16
        if kind in (WHEEL, HWHEEL):
            return self.pointer.on_wheel(high - 0x10000 if high & 0x8000 else high, kind == HWHEEL)
        if kind in BUTTONS:
            name, down = BUTTONS[kind]
            return self.pointer.on_button(f"x{high}" if name == "x" else name, down)
        return False

    def keyboard(self, code, kind, address):
        try:
            if code == 0 and self.take_key(KeyEvent.from_address(address)):
                return 1
        except Exception:
            pass
        return user32.CallNextHookEx(None, code, kind, address)

    def take_key(self, event):
        if event.dwExtraInfo == MARK:
            return False
        if event.scanCode == ALTGR_CTRL:
            return self.pointer.away is not None  # the other PC adds its own
        return self.pointer.on_key(event.vkCode, event.scanCode & 0xFF, bool(event.flags & KEY_EXTENDED),
                                   not event.flags & KEY_UP)
