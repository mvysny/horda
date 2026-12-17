"""What a click on a link that a program set shows over the terminal: the address that its text
hides, spelled out, with its host set apart, and a button that opens it; or what is funny about the
address, and nothing to open. See D_terminal_links and horda.links.judge."""

from PySide6.QtCore import QElapsedTimer, QPoint, Qt, Signal
from PySide6.QtGui import QFontMetrics, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from horda import links
from horda.ui.rows import heading, label, tooltip

MOST_WIDTH = 640
"""How wide the address may be shown, in pixels; a longer one loses its middle, and its tooltip
has it whole. The host, on a line of its own, is always whole."""

MARGIN = 4
"""How far it keeps from the terminal's edges, in pixels."""


class LinkPopup(QFrame):
    """Over a terminal, a child of the terminal's widget rather than a window of its own, which
    the terminal closes, `dismiss`, at a key or a press in it, or as it loses the focus or hides.
    It never takes the focus: the keys stay the terminal's. Its Open button gives the address to
    `opened`, but takes no click within the double-click time of the popup's showing: the second
    click of a double click on the link would otherwise open what nobody read."""

    opened = Signal(str)

    def __init__(self, terminal: QWidget) -> None:
        super().__init__(terminal)
        self._terminal = terminal
        self.setObjectName("link-popup")
        self.setStyleSheet(
            "#link-popup { background: palette(window); border: 1px solid palette(mid);"
            " border-radius: 8px; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(14, 10, 10, 10)
        self._said = heading("")
        self._address = label()
        self._open = QPushButton("Open")
        self._open.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._open.clicked.connect(self._opened)
        whole.addWidget(self._said)
        line = QHBoxLayout()
        line.addWidget(self._address, 1)
        line.addWidget(self._open)
        whole.addLayout(line)
        self._shown = QElapsedTimer()
        self._judged: links.Judged | None = None
        self.hide()

    @property
    def address(self) -> str | None:
        """The address that it asks about, if it shows one and may open it."""
        judged = self._judged
        return judged.address if judged is not None and judged.funny is None else None

    def ask(self, address: str, at: QPoint, line_height: int) -> None:
        """Shows the address of a link clicked at `at`, a point of the terminal's widget, or what is
        funny about it: below the line clicked, or above it where there is no room below, so that
        the pointer is never over the button."""
        judged = links.judge(address)
        self._judged = judged
        if judged.funny is None:
            self._said.setText(judged.host)
            metrics = QFontMetrics(self._address.font())
            elide = Qt.TextElideMode.ElideMiddle
            self._address.setText(metrics.elidedText(address, elide, MOST_WIDTH))
            self._address.setToolTip(tooltip(address))
            self._open.show()
        else:
            self._said.setText(f"{judged.funny}.")
            self._address.setText("Horda won't show it or open it.")
            self._address.setToolTip("")
            self._open.hide()
        self.adjustSize()
        width, height = self._terminal.width(), self._terminal.height()
        x = max(MARGIN, min(at.x() - 16, width - self.width() - MARGIN))
        y = at.y() + line_height
        if y + self.height() > height - MARGIN:
            y = max(MARGIN, at.y() - line_height - self.height())
        self.move(x, y)
        self.show()
        self.raise_()
        self._shown.start()

    def dismiss(self) -> None:
        self.hide()
        self._judged = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A press beside the button is the popup's: else the terminal below it would take it."""
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.accept()

    def _opened(self) -> None:
        address = self.address
        hints = QGuiApplication.styleHints()
        if address is None or self._shown.elapsed() < hints.mouseDoubleClickInterval():
            return
        self.dismiss()
        self.opened.emit(address)
