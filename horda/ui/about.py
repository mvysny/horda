"""The About dialog."""

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import horda
from horda import about
from horda.about import Version
from horda.apps import browse
from horda.releases import Releases
from horda.ui.rows import Button, dim, heading, label

WIDTH = 460

ICON_SIZE = 96


class About(QDialog):
    """Says what Horda is, which one runs and whether a newer one is out, in lines that can be
    selected, to be copied into a bug report; its buttons open the homepage and the source in the
    normal browser. Escape closes it."""

    def __init__(self, version: Version, releases: Releases, icon: QIcon, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("About Horda")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(WIDTH)
        picture = QLabel()
        picture.setPixmap(icon.pixmap(ICON_SIZE, ICON_SIZE))
        self._version = _line("Version …")
        self._releases = releases
        self._release = _line(releases.said)
        self._release.setVisible(bool(releases.said))
        releases.changed.connect(self._show_release)
        origin, engine = _line(about.origin()), _line(about.engine())
        rights = _line("© 2026 Martin Vysny, under the MIT License")
        for paler in (origin, engine, rights):
            dim(paler)
        self._problem = label(wrap=True, error=True)
        self._problem.setVisible(False)
        homepage, source, close = Button("Homepage"), Button("Source Code"), Button("Close")
        homepage.clicked.connect(lambda: browse(about.HOMEPAGE, self._fail))
        source.clicked.connect(lambda: browse(about.SOURCE, self._fail))
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addWidget(homepage)
        buttons.addWidget(source)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(24, 24, 24, 18)
        lines.setSpacing(12)
        lines.addWidget(picture, 0, Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(heading("Horda", big=True), 0, Qt.AlignmentFlag.AlignHCenter)
        summary = (horda.__doc__ or "").removeprefix("Horda: ")
        what = _line(summary[:1].upper() + summary[1:])
        for said in (what, self._version, self._release, origin, engine):
            lines.addWidget(said)
        lines.addWidget(rights)
        lines.addWidget(self._problem)
        lines.addLayout(buttons)
        close.setFocus()
        version.tell(self._show_version)

    def _show_version(self, text: str) -> None:
        if shiboken6.isValid(self):
            self._version.setText(f"Version {text}")

    def _show_release(self) -> None:
        self._release.setText(self._releases.said)

    def _fail(self, problem: str) -> None:
        self._problem.setText(problem)
        self._problem.setVisible(True)


def _line(text: str) -> QLabel:
    said = label(text, wrap=True)
    said.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return said
