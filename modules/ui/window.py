from PySide6.QtCore import QByteArray, QEvent, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from modules.core.link import MOST_PCS
from modules.core.options import new_code
from modules.core.session import Hosting, Joining
from modules.core.version import VERSION
from modules.ui.board import BoardPage
from modules.ui.cover import Cover
from modules.ui.join import JoinPage
from modules.ui.parts import STYLE, button, text
from modules.ui.settings import SettingsDialog
from modules.ui.start import StartPage
from modules.ui.theme import icon, set_theme, styled, tint_title_bar

REASONS = {  # why it is not connected, and whether it goes on trying when it knows a host
    "unreachable": "Can't reach the host. Check the address, and that Windows Firewall lets SimpleDisplay through there",
    "lost": "Lost the host",
    "bye": "The host disconnected this PC",
    "code": "That code is not right",
    "wait": "Too many wrong codes. The host lets nobody in for 30 seconds",
    "full": f"The host already has {MOST_PCS} PCs",
    "version": "The host has another version of SimpleDisplay",
    "stranger": "This is not the host you connected to before. Type its code to trust it",
    "self": "That is this PC",
}


class Window(QWidget):
    def __init__(self, options, hosting=Hosting, joining=Joining):
        super().__init__()
        self.setWindowTitle("SimpleDisplay")
        self.options = options
        self.make_hosting, self.make_joining = hosting, joining
        self.session = None
        self.setMinimumSize(800, 640)
        self.resize(1120, 740)
        self.restoreGeometry(QByteArray.fromBase64(options["window"].encode()))
        self.cover = Cover()
        self.cover.pressed.connect(self.pass_click)

        self.pages = QStackedWidget()
        self.start_page = StartPage()
        self.start_page.host.connect(self.host)
        self.start_page.join.connect(self.join)
        self.pages.addWidget(self.start_page)
        self.join_page = self.board = None
        layout = QVBoxLayout(self)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.make_bottom())

        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(self.open_settings)
        self.show_state()
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)
        if options["role"] == "host":
            self.host()
        elif options["role"] == "client":
            self.join()

    def make_bottom(self):
        bottom = QWidget()
        self.dot = text("●", "good")
        self.status = text()
        left = QHBoxLayout()
        left.addWidget(self.dot)
        left.addWidget(self.status)
        self.pause_button = button("  Pause", "The PCs stay connected, but the pointer stays on this one")
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button = button("  Stop")
        self.stop_button.clicked.connect(self.stop)
        self.settings_button = button(tip="Settings (Ctrl+,)", size=20)
        self.settings_button.clicked.connect(self.open_settings)
        right = QHBoxLayout()
        for part in (self.pause_button, self.stop_button, self.settings_button):
            right.addWidget(part)
        # Equal sides keep the version in the middle.
        layout = QGridLayout(bottom)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.addLayout(left, 0, 0, Qt.AlignLeft)
        layout.addWidget(text(f"SimpleDisplay {VERSION}", "about"), 0, 1)
        layout.addLayout(right, 0, 2, Qt.AlignRight)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(2, 1)
        return bottom

    # What this PC is

    @property
    def is_host(self):
        return isinstance(self.session, Hosting)

    def host(self):
        self.end_session()
        self.options.save(role="host")
        session = self.session = self.make_hosting(self.options, self)
        self.board = BoardPage(session.id, session.port, self.options["code"], self.options["speeds"])
        self.board.speed.connect(session.set_speed)
        self.board.renew.connect(self.renew_code)
        self.board.line_up.connect(session.line_up)
        self.board.disconnect_pc.connect(session.host.disconnect_pc)
        self.board.map.moved.connect(session.move_screens)
        session.parked.connect(self.hide_pointer)
        session.left.connect(lambda name: self.show_state(f"Lost {name}"))
        self.show_session()
        self.show_layout()
        self.open(self.board)

    def join(self):
        self.end_session()
        self.options.save(role="client")
        session = self.session = self.make_joining(self.options, self)
        self.join_page = JoinPage()
        self.join_page.join.connect(self.try_to_join)
        session.finder.changed.connect(lambda: self.join_page.show_hosts(session.finder.found))
        session.status.connect(self.show_status)
        session.parked.connect(self.hide_pointer)
        self.board = BoardPage(session.id)
        self.pages.addWidget(self.board)
        self.show_session()
        self.open(self.join_page)
        self.join_page.set_status("Looking for hosts")
        session.come_back()

    def show_session(self):
        self.session.changed.connect(self.show_layout)
        self.session.picture.connect(self.board.map.show_picture)
        self.session.active.connect(self.board.map.show_active)
        self.session.show(self.is_seen())

    def open(self, page):
        if self.pages.indexOf(page) < 0:
            self.pages.addWidget(page)
        self.apply_theme()
        self.pages.setCurrentWidget(page)
        self.show_state()

    def end_session(self):
        if self.session:
            self.session.close()
            self.session.deleteLater()
        for page in (self.board, self.join_page):
            if page:
                self.pages.removeWidget(page)
                page.deleteLater()
        self.session = self.board = self.join_page = None
        self.hide_pointer(False)

    def stop(self):
        """Disconnects a PC that joined. Otherwise it goes back to the first page."""
        if not self.is_host and self.session.connected:
            self.session.leave()
            return
        self.end_session()
        self.options.save(role="")
        self.pages.setCurrentWidget(self.start_page)
        self.show_state()

    # Joining

    def try_to_join(self, address, port, code):
        self.join_page.set_status("Connecting")
        self.session.join(address, port, code)

    def show_status(self, status):
        """What Joining says about the connection."""
        page = self.join_page
        if status == "joined":
            page.code.clear()
            self.open(self.board)
            return
        known, again = self.options["host"], self.session.again.isActive()
        if status == "trying":
            page.set_status(f"Connecting to {known['name']}")
        elif status == "left":
            page.set_status("Looking for hosts")
        elif status == "lost" and again:
            page.set_status(f"Lost {known['name']}. Waiting for it to come back")
        elif status == "unreachable" and again:
            page.set_status(f"Waiting for {known['name']}")
        else:
            page.set_status(REASONS.get(status, "The host said no"), False)
        page.show_hosts(self.session.finder.found)
        self.open(page)

    # Hosting

    def renew_code(self):
        self.options.save(code=new_code())
        self.session.host.set_code(self.options["code"])
        self.board.set_code(self.options["code"])

    def toggle_pause(self):
        self.session.pointer.pause(not self.session.pointer.paused)
        self.show_state()

    def hide_pointer(self, hidden):
        if hidden:
            self.cover.put(*(self.session.windows.parked if self.is_host else self.session.last))
        else:
            self.cover.hide()

    def pass_click(self, button):
        """A client only: the host keeps its clicks away from here."""
        if self.session and not self.is_host:
            self.session.show_for_click()
            if button:
                self.session.hands.press_again(button)

    # What it shows

    def show_layout(self):
        self.board.show_layout(self.session.names, self.session.screens)
        self.show_state()

    def show_state(self, news=""):
        """The line at the bottom."""
        session, paused = self.session, False
        if self.is_host:
            count, paused = len(session.names), session.pointer.paused
            if not session.port:
                words = "Windows doesn't let SimpleDisplay use the network"
            elif not session.works:
                words = "Windows doesn't let SimpleDisplay use the mouse and keyboard"
            elif paused:
                words = "Paused, the pointer stays on this PC"
            else:
                words = news or ("Waiting for other PCs" if count == 1 else f"{count} PCs connected")
        else:
            words = f"Connected to {session.client.host['name']}" if session and session.connected else ""
        self.status.setText(words)
        self.dot.setVisible(bool(words) and not paused)
        self.pause_button.setVisible(self.is_host)
        self.pause_button.setText("  Resume" if paused else "  Pause")
        self.pause_button.setIcon(icon("resume" if paused else "pause", paused))
        self.stop_button.setVisible(bool(session))
        self.stop_button.setText("  Stop hosting" if self.is_host else
                                 "  Disconnect" if session and session.connected else "  Back")

    def open_settings(self):
        dialog = SettingsDialog(self.options, self)
        if dialog.exec():
            self.options.save(**dialog.options())
            set_theme(self.options["theme"])
            self.apply_theme()
            if self.session:
                self.session.apply_options()

    def apply_theme(self):
        self.setStyleSheet(styled(STYLE))
        for page in (self.start_page, self.join_page, self.board):
            if page:
                page.apply_theme()
        self.stop_button.setIcon(icon("disconnect"))
        self.settings_button.setIcon(icon("settings"))
        self.show_state()
        tint_title_bar(self)
        self.update()

    # The window

    def is_seen(self):
        return self.isVisible() and not self.isMinimized()

    def come_forward(self):
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def tell_session(self):
        if self.session:
            self.session.show(self.is_seen())

    def showEvent(self, event):
        super().showEvent(event)
        tint_title_bar(self)
        self.tell_session()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.tell_session()

    def closeEvent(self, event):
        self.options.save(window=bytes(self.saveGeometry().toBase64()).decode())
        self.end_session()
        self.cover.close()
        super().closeEvent(event)
