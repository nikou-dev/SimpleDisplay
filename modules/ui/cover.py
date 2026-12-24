"""Hides the pointer of a PC while it is on another one: a tiny, almost invisible window with an empty pointer."""
import ctypes

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

SIZE = 12
TOPMOST, NO_ACTIVATE = -1, 0x0010


class Cover(QWidget):
    pressed = Signal(str)  # a click that was for the window below

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.BlankCursor)
        self.setWindowOpacity(0.01)

    def mousePressEvent(self, event):
        name = {Qt.LeftButton: "left", Qt.RightButton: "right", Qt.MiddleButton: "middle"}.get(event.button())
        if name:
            self.pressed.emit(name)

    def wheelEvent(self, _):
        self.pressed.emit("")

    def put(self, x, y):
        self.show()
        # Windows itself wants real pixels, whatever the display scale is.
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(int(self.winId())), ctypes.c_void_p(TOPMOST),
                                          x - SIZE // 2, y - SIZE // 2, SIZE, SIZE, NO_ACTIVATE)
