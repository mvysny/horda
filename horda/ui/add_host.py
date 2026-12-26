"""What adding a host asks: that the Gateway is set up there, and whether the key that answers is
the host's."""

from collections.abc import Callable
from getpass import getuser

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from horda import gateway
from horda.gateway import HostKey, Keys
from horda.hosts import VmHost
from horda.ui.rows import Button, heading, label

WIDTH = 620

PASTE = "Or paste here what the setup printed, and Horda compares"


class AddHost(QDialog):
    """Says how to set the Gateway up on the host, with Horda's own key, and shows the key that the
    host answers with. Once the user says that it is the host's, or pasted what the setup printed
    and it is the same, Horda keeps it, logs in and looks for the Gateway. Enter presses the button
    only once something is pasted: the Enter that opened the dialog may come twice. `added` says
    that it answered; until then the dialog stays, with what is wrong, and tries again when asked.
    Never by itself: sshd shuts out for a while whoever comes again and again with a key it doesn't
    take.

    Cancelled, it forgets the host's key again.
    """

    added = Signal()

    def __init__(self, host: VmHost, keys: Keys, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add a host")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(WIDTH)
        self._host = host
        self._keys = keys
        self._key: HostKey | None = None
        """What answered at the host's address."""
        self._accepted = False
        self._stop: Callable[[], None] = lambda: None
        """What ends the login under way."""
        self._command = QLineEdit(readOnly=True)
        self._command.setFont(_monospace())
        copy = Button("Copy")
        copy.setAutoDefault(False)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self._command.text()))
        command = QHBoxLayout()
        command.addWidget(self._command, 1)
        command.addWidget(copy)
        self._shown = label(f"Asking {host.name}…", wrap=True)
        self._shown.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._pasted = QLineEdit(placeholderText=PASTE)
        self._pasted.textChanged.connect(self._typed)
        self._said = label(wrap=True)
        self._said.setVisible(False)
        self._problem = label(wrap=True, error=True)
        self._problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._problem.setVisible(False)
        buttons = QDialogButtonBox()
        cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self._button = buttons.addButton("It is the same", QDialogButtonBox.ButtonRole.ActionRole)
        self._button.clicked.connect(self._go_on)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(24, 24, 24, 18)
        lines.setSpacing(12)
        lines.addWidget(heading(f"Add {host.name}"))
        lines.addWidget(
            _text(
                f"1. Set the Gateway up on {host.name}, unless it is, in a terminal there, from the"
                " checkout of it. The first word after setup is your login in the VMs."
            )
        )
        lines.addLayout(command)
        lines.addWidget(
            _text("2. Compare the key that answers with the one that the setup printed.")
        )
        for widget in (self._shown, self._pasted, self._said, self._problem, buttons):
            lines.addWidget(widget)
        self._pasted.setFocus()
        self.finished.connect(self._ended)
        self._look_up()

    def _look_up(self) -> None:
        """Asks the host for its key, once Horda has its own: without that there is no command to
        show, and nothing to log in with."""
        self._busy(f"Asking {self._host.name} for its key…")
        self._keys.public(self._show_command, self._no_key)

    def _show_command(self, public: str) -> None:
        if shiboken6.isValid(self):
            self._command.setText(f"sudo ./setup {getuser()} '{public}'")
            self._command.setCursorPosition(0)
            gateway.look_up(self._host, self._found, self._no_answer)

    def _no_key(self, problem: str) -> None:
        if shiboken6.isValid(self):
            self._shown.setText(f"Horda didn't ask {self._host.name} yet.")
            self._fail(problem)

    def _no_answer(self, problem: str) -> None:
        if shiboken6.isValid(self):
            self._shown.setText(f"{self._host.name} doesn't answer yet.")
            self._fail(problem)

    def _found(self, key: HostKey) -> None:
        if not shiboken6.isValid(self):
            return
        self._key = key
        self._busy(None)
        self._shown.setFont(_monospace())
        self._shown.setText(str(key))
        self._button.setText("It is the same")
        self._typed()

    def _typed(self) -> None:
        self._problem.setVisible(False)
        self._button.setDefault(bool(self._pasted.text().strip()))

    def _go_on(self) -> None:
        """The button: the key is the host's, or what failed is to be tried again."""
        if self._key is None:
            self._look_up()
            return
        pasted = self._pasted.text().strip()
        try:
            if pasted and not self._key.is_said_by(pasted):
                raise ValueError(
                    f"That is another key: what answers as {self._host.name} may not be it."
                )
            self._keys.accept(self._host, self._key)
        except (ValueError, OSError) as e:
            self._complain(str(e))
            return
        self._accepted = True
        self._busy(f"Logging in to {self._host.name}…")
        self._stop = gateway.check(self._keys, self._host, self._good, self._fail)

    def _good(self) -> None:
        self.accept()
        self.added.emit()

    def _ended(self, result: int) -> None:
        self._stop()
        if self._accepted and result != QDialog.DialogCode.Accepted:
            self._keys.forget(self._host)

    def _busy(self, doing: str | None) -> None:
        self._said.setText(doing or "")
        self._said.setVisible(doing is not None)
        self._problem.setVisible(False)
        self._button.setEnabled(doing is None)

    def _fail(self, problem: str) -> None:
        if not shiboken6.isValid(self):
            return
        self._busy(None)
        self._button.setText("Try again")
        self._button.setDefault(True)
        if not self._pasted.hasFocus():
            # As the button was disabled, the focus went on to Cancel, which Enter would press.
            self._button.setFocus()
        self._complain(problem)

    def _complain(self, problem: str) -> None:
        """ssh's words, the Gateway's or Horda's: plain text."""
        self._problem.setText(problem)
        self._problem.setVisible(True)
        lines = self.layout()
        if lines is not None and self.isVisible():
            # Qt makes room for a wrapped text only as it shows the dialog.
            self.resize(self.width(), max(self.height(), lines.totalHeightForWidth(self.width())))


def _text(text: str) -> QLabel:
    return label(text, wrap=True)


def _monospace() -> QFont:
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
