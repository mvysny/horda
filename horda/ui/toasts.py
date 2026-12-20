"""Short messages at the bottom of the window."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from horda.ui.rows import label, tool_button


class Toast(QFrame):
    """A message, plain text, which the mouse can select, as it may have a command to copy. With a
    timeout of 0 it stays until its x is clicked."""

    def __init__(self, text: str, seconds: float) -> None:
        super().__init__()
        self.setObjectName("toast")
        self.setStyleSheet(
            "#toast { background: rgba(40, 40, 40, 0.92); border-radius: 12px; }"
            " #toast QLabel, #toast QToolButton { color: white; }"
        )
        self.text = text
        line = QHBoxLayout(self)
        line.setContentsMargins(16, 8, 8, 8)
        said = label(text, wrap=True)
        said.setMaximumWidth(700)
        said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        line.addWidget(said, 1)
        close = tool_button("Close", text="✕")
        close.clicked.connect(self.dismiss)
        line.addWidget(close)
        if seconds:
            QTimer.singleShot(round(seconds * 1000), self, self.dismiss)

    def dismiss(self) -> None:
        self.hide()
        self.deleteLater()


class Toasts(QWidget):
    """The messages, newest at the bottom, over whatever is beneath them."""

    def __init__(self) -> None:
        super().__init__()
        self._stack = QVBoxLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 24)
        self._stack.setSpacing(6)

    def say(self, text: str, seconds: float = 5) -> Toast:
        """Plain text, never markup; for `seconds`, or until closed with 0."""
        toast = Toast(text, seconds)
        self._stack.addWidget(toast, 0, Qt.AlignmentFlag.AlignHCenter)
        self.raise_()
        return toast
