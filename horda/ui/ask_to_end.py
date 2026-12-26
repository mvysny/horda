"""The question before a tab closes while something in it still runs."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from horda.ui.rows import destructive, heading, label


def ask_to_end(
    parent: QWidget, question: str, text: str, end: str, chosen: Callable[[bool], None]
) -> None:
    """Asks in a dialog over the window; `chosen` gets whether the user pressed `end`. Enter
    doesn't: it cancels. For the buttons' order and the red, see D_buttons. The
    texts may be a VM's words: plain."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"{end}?")
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    lines = QVBoxLayout(dialog)
    lines.setContentsMargins(24, 24, 24, 18)
    lines.setSpacing(12)
    lines.addWidget(heading(question))
    lines.addWidget(label(text, wrap=True))
    buttons = QDialogButtonBox()
    cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
    ending = buttons.addButton(end, QDialogButtonBox.ButtonRole.DestructiveRole)
    destructive(ending)
    cancel.setDefault(True)
    cancel.clicked.connect(dialog.reject)
    ending.clicked.connect(dialog.accept)
    lines.addWidget(buttons)
    dialog.finished.connect(lambda result: chosen(result == QDialog.DialogCode.Accepted))
    dialog.open()
