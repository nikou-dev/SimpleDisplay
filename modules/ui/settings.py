"""The window to change the options."""
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout

from modules.core.options import THEMES
from modules.ui.theme import styled, tint_title_bar

STYLE = """
QLabel#hint { color: {faint text}; }
QFrame#card { background: {card}; border: 1px solid {card edge}; border-radius: 8px; }
QFrame#line { background: {card edge}; border: none; }
"""


class SettingsDialog(QDialog):
    def __init__(self, options, parent):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setStyleSheet(styled(STYLE))
        self.theme = QComboBox()
        self.theme.addItems(THEMES)
        self.theme.setFixedWidth(120)
        self.theme.setCurrentText(options["theme"])
        self.clipboard = self.check("Share copied text", options["clipboard"])
        self.pictures = self.check("Show pictures of my screens", options["pictures"])

        card = QFrame()
        card.setObjectName("card")
        rows = QVBoxLayout(card)
        rows.setContentsMargins(16, 10, 14, 10)
        rows.setSpacing(10)
        for name, hint, control in (
                ("Theme", "", self.theme),
                ("Share copied text", "Copy on one PC and paste on another", self.clipboard),
                ("Show pictures of my screens", "Small ones, on all connected PCs", self.pictures)):
            if rows.count():
                line = QFrame()
                line.setObjectName("line")
                line.setFixedHeight(1)
                rows.addWidget(line)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(QLabel(name))
            if hint:
                small = QLabel(hint)
                small.setObjectName("hint")
                text.addWidget(small)
            row = QHBoxLayout()
            row.addLayout(text)
            row.addStretch()
            row.addWidget(control)
            rows.addLayout(row)

        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(18)
        layout.addWidget(card)
        layout.addWidget(box)
        self.setMinimumWidth(420)

    @staticmethod
    def check(name, on):
        box = QCheckBox()
        box.setAccessibleName(name)
        box.setChecked(on)
        return box

    def showEvent(self, event):
        super().showEvent(event)
        tint_title_bar(self)

    def options(self):
        return {"theme": self.theme.currentText(), "clipboard": self.clipboard.isChecked(),
                "pictures": self.pictures.isChecked()}
