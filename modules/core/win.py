"""The parts of Windows that hooks.py and hands.py share."""
import ctypes
from ctypes import wintypes

MARK = 0x53444953  # on the input that SimpleDisplay makes itself
SM_SWAPBUTTON, SM_MOUSEPRESENT = 23, 19
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class InputUnion(ctypes.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput)]


class Input(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", InputUnion)]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SendInput.argtypes = wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int
user32.GetCursorPos.argtypes = ctypes.POINTER(wintypes.POINT),
user32.SetCursorPos.argtypes = ctypes.c_int, ctypes.c_int
user32.GetClipCursor.argtypes = ctypes.POINTER(wintypes.RECT),
user32.OpenInputDesktop.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.CloseDesktop.argtypes = wintypes.HANDLE,


def desktop():
    """All screens of this PC together: left, top, width, height."""
    return tuple(user32.GetSystemMetrics(name) for name in (
        SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN))


def cursor():
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def is_button_down():
    return any(user32.GetAsyncKeyState(button) & 0x8000 for button in (1, 2, 4))


def is_locked():
    """Whether Windows shows the lock screen or an administrator prompt. No program gets input there."""
    handle = user32.OpenInputDesktop(0, False, 0x0100)
    if handle:
        user32.CloseDesktop(handle)
    return not handle
