"""The line at the bottom of Projects that says that a newer Horda is out."""

from PySide6.QtWidgets import QHBoxLayout, QWidget

from horda import releases
from horda.apps import browse
from horda.releases import Releases
from horda.ui.rows import Button, label


class NewRelease(QWidget):
    """Which release is out, and a button that opens its page in the normal browser: always
    `releases.LATEST`, never an address that came with an answer. Hidden while none is newer."""

    def __init__(self, found: Releases) -> None:
        super().__init__()
        self._found = found
        self._said = label()
        see = Button("See the Release")
        see.clicked.connect(self._open)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(12)
        line.addStretch(1)
        line.addWidget(self._said)
        line.addWidget(see)
        line.addStretch(1)
        self.hide()
        found.changed.connect(self._show)

    def _show(self) -> None:
        self._said.setText(f"Horda {self._found.newer} is out")
        self.setVisible(self._found.newer is not None)

    def _open(self) -> None:
        browse(releases.LATEST, self._said.setText)
