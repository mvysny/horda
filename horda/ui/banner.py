"""Something said above a tab's page, which stays until it is put right or closed."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout

from horda.ui.rows import Button, label


class Banner(QFrame):
    """A line of plain text across the top, and a button: hidden until something is said."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("banner")
        self.setStyleSheet("#banner { background: rgba(53, 132, 228, 0.18); }")
        self._said = label(wrap=True)
        self._said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._button = Button("Close")
        # The keys stay where they were, as in a terminal below.
        self._button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._button.clicked.connect(self._clicked)
        self._act: Callable[[], None] | None = None
        line = QHBoxLayout(self)
        line.setContentsMargins(12, 6, 12, 6)
        line.addWidget(self._said, 1)
        line.addWidget(self._button)
        self.setVisible(False)

    def say(
        self, text: str, button: str | None = "Close", act: Callable[[], None] | None = None
    ) -> None:
        """Shows `text`, the VM's words too: plain text. The button says `button` and does `act`;
        without `act` it closes the banner, and without `button` there is none."""
        self._said.setText(text)
        self._button.setText(button or "")
        self._button.setVisible(button is not None)
        self._act = act
        self.setVisible(True)

    def _clicked(self) -> None:
        if self._act is None:
            self.hide()
        else:
            self._act()
