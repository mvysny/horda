"""What Alt+T and then W and D ask: which worktree of a project to open or make, and whether to
delete one, which is also asked once its last tab closed. Each asks git in the VM by itself. See
D_worktrees."""

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from horda import process, shell, worktrees
from horda.ui.rows import destructive, heading, label
from horda.ui.terminal_tab import TerminalTab
from horda.way import Way
from horda.worktrees import Losses, Project, Worktree

WIDTH = 480

NAME = "The name of a worktree, there or new"

_WORKTREE = Qt.ItemDataRole.UserRole
"""Where a line of the list keeps its worktree."""


class PickWorktree(QDialog):
    """Lists the worktrees of the project that `folder` is in, whoever made them, and asks for a
    name: typing narrows the list, and where no worktree has that very name, its last line makes
    one. Up and Down go through the lines; Enter opens or makes the one chosen, the best match
    unless the arrows chose another, and so does a double click. Enter before the VM has answered
    counts once it has.

    `picked` gets the Worktree, once it is there. `folder` is below the home folder of `way`'s
    VM; a new worktree starts from the commit that it has checked out.
    """

    picked = Signal(object)

    def __init__(self, way: Way, folder: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Worktree")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(WIDTH)
        self._way = way
        self._folder = folder
        self._project: Project | None = None
        """What git said; None until then, or if it didn't."""
        self._entered = False
        """Enter was pressed before git answered, and nothing typed since."""
        self._heading = heading("Open a worktree")
        self._name = QLineEdit(placeholderText=NAME)
        self._name.textChanged.connect(self._typed)
        self._list = QListWidget()
        # The focus stays in the name, whose arrows come to keyPressEvent.
        self._list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._list.currentItemChanged.connect(self._say_what_enter_does)
        self._list.itemDoubleClicked.connect(self._enter)
        self._said = label("Asking git…", wrap=True)
        self._problem = label(wrap=True, error=True)
        self._problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._problem.setVisible(False)
        buttons = QDialogButtonBox()
        cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        cancel.clicked.connect(self.reject)
        cancel.setAutoDefault(False)
        self._button = buttons.addButton("Open", QDialogButtonBox.ButtonRole.ActionRole)
        self._button.setDefault(True)  # Enter in the name presses it
        self._button.clicked.connect(self._enter)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(24, 24, 24, 18)
        lines.setSpacing(12)
        for widget in (self._heading, self._name, self._list, self._said, self._problem, buttons):
            lines.addWidget(widget)
        self._fill()
        # Held while the dialog is there, so that making one needs no new connection; let go as it
        # is deleted, which is also how it ends with the window.
        way.ask_sh(worktrees.list_command(folder), self._answered, fine=(0, worktrees.NO_GIT))

    def lines(self) -> list[str]:
        """What the list says, the line that Enter takes in brackets."""
        said = []
        for place in range(self._list.count()):
            item = self._list.item(place)
            said.append(f"[{item.text()}]" if item is self._list.currentItem() else item.text())
        return said

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Up and Down, which the name leaves alone."""
        steps = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}
        step = steps.get(Qt.Key(event.key()))
        if step is None:
            super().keyPressEvent(event)
            return
        place = self._list.currentRow() + step
        if 0 <= place < self._list.count():
            self._list.setCurrentRow(place)

    def _answered(self, answer: process.Answer) -> None:
        if not shiboken6.isValid(self):
            return
        self._said.setVisible(False)
        if answer.status == worktrees.NO_GIT:
            self._fail(_no_git(self._way))
            return
        if answer.error is not None:
            self._fail(answer.error)
            return
        try:
            self._project = worktrees.parse_project(self._folder, answer.output)
        except ValueError as e:
            self._fail(str(e))
            return
        name = Worktree(self._project.folder, "").project_name
        self._heading.setText(f"Open a worktree of {name}")
        self._fill()
        if self._entered:
            self._enter()

    def _typed(self) -> None:
        self._entered = False
        self._problem.setVisible(False)
        self._fill()

    def _fill(self) -> None:
        """The worktrees whose names have what was typed, the very one first, and then the new
        one."""
        typed = self._name.text().strip()
        self._list.clear()
        if self._project is not None:
            there = self._project.worktrees
            found = [each for each in there if typed.casefold() in each.name.casefold()]
            for each in sorted(found, key=lambda each: each.name != typed):
                branch = there[each]
                on = f" · {branch or 'no branch'}" if branch != each.branch else ""
                self._add(each.name + on, each)
            new = Worktree(self._project.folder, typed)
            if "/" in typed:
                self._fail("The name of a worktree has no / in it")
            elif typed and new not in there:
                self._add(f"New worktree {typed}", new)
        self._list.setCurrentRow(0)
        self._say_what_enter_does()

    def _add(self, text: str, worktree: Worktree) -> None:
        item = QListWidgetItem(text)  # plain text, as any item's
        item.setData(_WORKTREE, worktree)
        self._list.addItem(item)

    def _chosen(self) -> Worktree | None:
        item = self._list.currentItem()
        chosen = None if item is None else item.data(_WORKTREE)
        return chosen if isinstance(chosen, Worktree) else None

    def _say_what_enter_does(self) -> None:
        chosen = self._chosen()
        new = chosen is not None and not self._is_there(chosen)
        self._button.setText("Make" if new else "Open")
        waits = self._project is None and bool(self._name.text().strip())
        self._button.setEnabled(chosen is not None or waits)

    def _is_there(self, worktree: Worktree) -> bool:
        return self._project is not None and worktree in self._project.worktrees

    def _enter(self) -> None:
        chosen = self._chosen()
        if chosen is None:
            self._entered = self._project is None
        elif self._is_there(chosen):
            self._pick(chosen)
        else:
            self._make(chosen)

    def _pick(self, worktree: Worktree) -> None:
        self.accept()
        self.picked.emit(worktree)

    def _make(self, worktree: Worktree) -> None:
        self._busy(f"Making {worktree.name}…")

        def made(answer: process.Answer) -> None:
            # Cancelled meanwhile: it is made all the same, and listed the next time.
            if not shiboken6.isValid(self) or self.isHidden():
                return
            if answer.error is None:
                self._pick(worktree)
                return
            self._busy(None)
            self._fail(answer.error)

        self._way.ask_sh(worktrees.add_command(self._folder, worktree), made)

    def _busy(self, doing: str | None) -> None:
        """Says what it does, and takes no keys but Escape until it is done."""
        self._said.setText(doing or "")
        self._said.setVisible(doing is not None)
        self._problem.setVisible(False)
        for widget in (self._name, self._list, self._button):
            widget.setEnabled(doing is None)
        self._name.setFocus()

    def _fail(self, problem: str) -> None:
        """Git's words, or Horda's: plain text."""
        self._problem.setText(problem)
        self._problem.setVisible(True)
        _grow(self)


class DeleteWorktree(QDialog):
    """Asks whether to delete a worktree with its tabs, once the VM said what would be lost with
    it, or what runs in its `terminals`. Enter doesn't delete: it cancels. `confirmed` says that
    the user wants it gone, and whether git has to be forced to lose files; the window then closes
    the tabs. `looked` says that the VM answered, and whether there is a worktree that can be
    deleted: with no `tabs` left, the window shows the dialog only then."""

    confirmed = Signal(bool)
    looked = Signal(bool)

    def __init__(
        self,
        way: Way,
        worktree: Worktree,
        tabs: int,
        terminals: list[TerminalTab],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Delete the worktree?")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(WIDTH)
        self._way = way
        self._worktree = worktree
        closing = "Its tab closes" if tabs == 1 else f"Its {tabs} tabs close"
        self._tabs = closing if tabs else "Its last tab is closed"
        self._terminals = terminals
        self._forced = False
        self._text = label("Looking at what would be lost…", wrap=True)
        self._text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QDialogButtonBox()
        leave = "Cancel" if tabs else "Keep"
        cancel = buttons.addButton(leave, QDialogButtonBox.ButtonRole.RejectRole)
        self._button = buttons.addButton("Delete", QDialogButtonBox.ButtonRole.DestructiveRole)
        destructive(self._button)
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        self._button.clicked.connect(self._confirm)
        self._button.setEnabled(False)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(24, 24, 24, 18)
        lines.setSpacing(12)
        title = f"Delete the worktree {worktree.name} of {worktree.project_name}?"
        for widget in (heading(title), self._text, buttons):
            lines.addWidget(widget)
        # Else Delete, the first button, has the focus if the dialog is shown once the VM answered,
        # and Enter presses the button that has it, not the default.
        cancel.setFocus()
        sessions = [terminal.session for terminal in terminals]
        fine = (0, worktrees.GONE, worktrees.NO_GIT, worktrees.NO_WORKTREE)
        # All of one keeper: it is changed only while there is no terminal.
        keeper = terminals[0].keeper if terminals else shell
        command = worktrees.losses_command(worktree, sessions, keeper)
        way.ask_sh(command, self._answered, fine=fine)

    def _confirm(self) -> None:
        self.accept()
        self.confirmed.emit(self._forced)

    def _answered(self, answer: process.Answer) -> None:
        if not shiboken6.isValid(self):
            return
        losses = worktrees.parse_losses(answer.output)
        there = False
        where = f"~/{self._worktree.folder}"
        if answer.status == worktrees.NO_GIT:
            self._text.setText(_no_git(self._way))
        elif answer.status == worktrees.NO_WORKTREE:
            self._text.setText(f"{where} is no worktree of git's, so Horda leaves it alone.")
        elif answer.error is not None:
            self._text.setText(answer.error)
        elif losses.locked is not None:
            why = f": {losses.locked}" if losses.locked else ""
            self._text.setText(
                f"It is locked{why}. Once git worktree unlock lets it go, try again."
            )
        else:
            gone = answer.status == worktrees.GONE
            there = not gone
            files = f"{where} is gone already." if gone else self._losses(losses)
            self._text.setText("\n\n".join([f"{self._tabs}. {files}", *self._running(losses)]))
            self._forced = losses.forced
            self._button.setText("Close its tabs" if gone else "Delete")
            self._button.setEnabled(True)
        _grow(self)
        self.looked.emit(there)

    def _losses(self, losses: Losses) -> str:
        """What goes with the folder, and what stays."""
        said = [f"~/{self._worktree.folder} goes, with the files that git ignores, such as .env."]
        if losses.changed:
            more = ", …" if losses.changed > len(losses.files) else ""
            files = (
                "1 file that isn't"
                if losses.changed == 1
                else f"{losses.changed} files that aren't"
            )
            said.append(f"Lost: {files} committed: {', '.join(losses.files)}{more}")
        if losses.commits:
            said.append(f"Lost: {_commits(losses.commits)} on no branch.")
        if losses.submodules:
            said.append("It has submodules, whose own commits go too.")
        into = losses.into or f"what {self._worktree.project_name} has checked out"
        if losses.merged:
            said.append(f"Everything else in it is committed, and merged into {into}.")
        if losses.unmerged:
            said.append(f"Not merged into {into}: {_commits(losses.unmerged)}.")
        if losses.kept:
            branch, only = self._worktree.branch, _commits(losses.kept)
            said.append(f"The branch {branch} stays, with {only} that no other has.")
        return "\n\n".join(said)

    def _running(self, losses: Losses) -> list[str]:
        """What ends with the tabs: an agent that is thinking runs nothing, but says it works."""
        working = [
            terminal.title or terminal.name
            for terminal in self._terminals
            if terminal.status is not None and terminal.status.state == "working"
        ]
        said = [f"Still running: {', '.join(losses.running)}"] if losses.running else []
        return said + ([f"Still working: {', '.join(working)}"] if working else [])


def _grow(dialog: QDialog) -> None:
    """Makes room for a text that came once the dialog was shown: Qt makes a dialog as high as a
    wrapped text needs only as it shows it, and cuts a longer one off."""
    lines = dialog.layout()
    if lines is not None and dialog.isVisible():
        needed = lines.totalHeightForWidth(dialog.width())
        if needed > dialog.height():
            dialog.resize(dialog.width(), needed)


def _commits(count: int) -> str:
    return "1 commit" if count == 1 else f"{count} commits"


def _no_git(way: Way) -> str:
    return f"{way.vm.label} has no git, which worktrees need."
