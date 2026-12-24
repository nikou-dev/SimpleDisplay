"""SimpleDisplay: one mouse and keyboard for up to 10 PCs."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

from modules.core.instance import Instance
from modules.core.options import Options
from modules.ui.parts import ICON
from modules.ui.theme import set_theme
from modules.ui.window import Window


class Style(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_Slider_AbsoluteSetButtons:
            return Qt.LeftButton.value  # a click on a slider goes there, not just one step closer
        return super().styleHint(hint, option, widget, returnData)


def main():
    import ctypes
    # Without its own ID, the taskbar shows Python's icon.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SimpleDisplay")
    sys.setswitchinterval(0.001)  # the hooks wait for the rest of the app no longer than this, in seconds
    app = QApplication(sys.argv)
    app.setStyle(Style())
    app.setWindowIcon(QIcon(str(ICON)))
    instance = Instance()
    if not instance.first:
        instance.call()
        return 0
    options = Options()
    set_theme(options["theme"])
    window = Window(options)
    instance.opened.connect(window.come_forward)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
