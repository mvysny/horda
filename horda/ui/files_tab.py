"""A commander between this computer and a VM: two panes of files, and the keys that copy from one
to the other."""

import logging
import os
import time
from collections.abc import Callable
from dataclasses import replace
from functools import cache, partial
from pathlib import Path
from queue import SimpleQueue

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon, QKeyEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from horda import process, shell, ssh, state, wake
from horda.boxes import VM
from horda.copying import Answer, Choice, Job, Progress, Stopped, TooMany
from horda.files import (
    Entry,
    FilesError,
    Here,
    Kind,
    Lost,
    Side,
    Start,
    edited,
    inside,
    readable,
    split,
    start_of,
    to_edit,
)
from horda.master import Master
from horda.sftp import There
from horda.state import StateError
from horda.ui.ask_to_end import ask_to_end
from horda.ui.banner import Banner
from horda.ui.cover import Cover, Question, Underway, Viewer
from horda.ui.files_pane import Pane, many
from horda.ui.rows import Button
from horda.ui.tint import symbolic
from horda.worker import Worker

RETRY_SECONDS = (0, 1, 2, 5, 10, 30)
"""How long the tab waits before each try to connect again; the last one for every further try."""

STEADY_SECONDS = 30
"""How long a connection has to last for the tries to start from the first again: an SFTP server may
greet and then fail at whatever is asked of it."""

STOP_SECONDS = 3
"""How long what the user stopped has to end by itself, before the connection goes."""

MOST_NAMED = 10
"""Of what was left out of a copy, how much is named."""


@cache
def files_icon() -> QIcon:
    """Adwaita's folder, in the colour of the window's text, see `close_icon`."""
    return symbolic(QIcon.fromTheme("folder-symbolic").pixmap(32, 32))


class FilesTab(QWidget):
    """This computer's files beside a VM's, to copy them both ways, as Krusader does: lists of names
    and the F keys. The left pane is always the VM's, and the right one turns to it and back. The
    VM's starts in `folder`, below the home folder there or from the root if it starts with `/`, or
    where the shell of the terminal marked `follow` is; this computer's where it was last. See
    D_files_tab.

    It goes through `master`, the connection that the VM's terminals share, which it holds while it
    is open, and connects again by itself. Whatever waits for a disk or the VM does so on a thread
    of the tab's own, one thing after the other. While a copy is under way the panes wait behind a
    Cover, the other tabs go on, and closing the tab asks first, see `end`."""

    def __init__(
        self, vm: VM, folder: str, master: Master, state_path: Path, follow: str | None = None
    ) -> None:
        super().__init__()
        self.vm = vm
        self._master = master
        self._state_path = state_path
        self._start_in = folder
        self._follow = follow
        self._colour: str | None = None
        self._worker = Worker()
        self._here = Here()
        self._there: There | None = None
        """The VM's files, while it is connected."""
        self._opening: There | None = None
        """What is to be it, while it connects."""
        self._home = b""
        """The VM's home folder; empty until it said so."""
        self._vm_folder = b""
        """Where the VM's panes start."""
        self._asked: dict[Pane, int] = {}
        """How many folders were asked for in each pane: what another one's answer says is late."""
        self._job: Job | None = None
        self._doing = ""
        self._answers: SimpleQueue[Answer] | None = None
        """Where the job waits for the user's answer, while it does."""
        self._attempt = 0
        """Counted up when a connection starts or the tab closes; what is under way is dropped."""
        self._failures = 0
        self._since = 0.0
        """When the connection came, by time.monotonic()."""
        self._closed = False
        self._waiting: list[Callable[[], None]] = []
        """What `when_over` is to call."""

        self._banner = Banner()
        self.left = Pane(remote=True, turns=False)
        self.right = Pane(remote=False, turns=True)
        self.active = self.left
        self._local_folder = b""
        panes = QHBoxLayout()
        panes.setSpacing(1)
        for pane in (self.left, self.right):
            panes.addWidget(pane, 1)
            pane.wanted.connect(partial(self._list, pane))
            pane.opened.connect(self._view)
            pane.left.connect(self._other_pane)
            pane.focused.connect(partial(self._activate, pane))
            pane.dropped.connect(partial(self._dropped, pane))
        self.right.turned.connect(self._turn)
        self._keys: dict[Qt.Key, Callable[[], None]] = {}
        keys = QHBoxLayout()
        keys.setContentsMargins(6, 4, 6, 4)
        for key, name, act in (
            (Qt.Key.Key_F2, "F2 Rename", self._rename),
            (Qt.Key.Key_F3, "F3 View", self._view),
            (Qt.Key.Key_F5, "F5 Copy", partial(self._copy, False)),
            (Qt.Key.Key_F6, "F6 Move", partial(self._copy, True)),
            (Qt.Key.Key_F7, "F7 New Folder", self._make_folder),
            (Qt.Key.Key_F8, "F8 Delete", self._delete),
        ):
            self._keys[key] = act
            button = Button(name)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, act=act: act())
            keys.addWidget(button, 1)
        self._page = QWidget()
        page = QVBoxLayout(self._page)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._banner)
        page.addLayout(panes, 1)
        page.addLayout(keys)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.addWidget(self._page)
        self.cover = Cover(self)
        self.setFocusProxy(self.left)

        self._let_go = master.hold()
        self._unwatch = wake.watch(self._woken)
        self._paint_panes()
        self._activate(self.left)
        self._list_nearest(self.right, self._last_here())
        self._connect()

    @property
    def tab_title(self) -> str:
        return "Files"

    @property
    def tab_tooltip(self) -> str:
        return f"{self.vm.label} · Files"

    @property
    def tab_icon(self) -> QIcon:
        return files_icon()

    @property
    def folder(self) -> str:
        """The folder that the VM's pane shows, the one with the keys if both are the VM's: where a
        terminal opens from this tab, as a TerminalTab's `folder`."""
        pane = self.active if self.active.remote else self.left
        if not pane.folder:
            return self._start_in
        if pane.folder == self._home:
            return ""
        path = os.fsdecode(pane.folder)
        return path.removeprefix(os.fsdecode(self._home).rstrip("/") + "/")

    @property
    def where(self) -> str:
        """`folder` as the user reads it: `~/work/shop`, `/srv` or `~`."""
        if self.folder.startswith("/"):
            return self.folder
        return f"~/{self.folder}" if self.folder else "~"

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        font = self.font()
        font.setPointSizeF(QWidget().font().pointSizeF() * level)
        self.setFont(font)
        for pane in (self.left, self.right):
            pane.fit()

    def paint(self, colour: str | None) -> None:
        """The VM's colour, which the user may change; None for none."""
        self._colour = colour
        self._paint_panes()

    def end(self, done: Callable[[bool], None]) -> None:
        """The user closes the tab: asks first if something is under way. `done` gets whether the
        tab may close."""
        if self._job is None:
            done(True)
            return
        ask_to_end(
            self,
            f"Stop it and close the tab of {self.vm.label}?",
            f"Still {self._doing.lower()} {self._job.progress.name}".rstrip(),
            "Stop and close",
            lambda end: done(end) if not self._closed else None,
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        """The tab or the window was closed: what is under way stops, and has a moment to clean up
        after itself, for which the connection stays, see `when_over`."""
        self._closed = True
        self._attempt += 1
        self._unwatch()
        self._unwatch = lambda: None
        if self._opening is not None:
            self._opening.stop()
        if self._job is None:
            self._worker.end()
            self._over()
        else:
            self._stop()
            if self._answers is not None:
                self._answers.put(Answer(Choice.STOP))
            self._worker.end(self._over)
        event.accept()

    def when_over(self, call: Callable[[], None]) -> None:
        """Calls it once the closed tab needs the connection no more: at once, unless what was under
        way still cleans up after itself. Maybe only at Horda's own end, see Worker.end."""
        if self._job is None:
            call()
        else:
            self._waiting.append(call)

    def _over(self) -> None:
        self._job = None
        if self._there is not None:
            self._there.stop()
        self._let_go()
        self._let_go = lambda: None
        waiting, self._waiting = self._waiting, []
        for call in waiting:
            call()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        act = self._keys.get(Qt.Key(event.key()))
        if not self.cover.isHidden():
            return
        if act is not None and held == Qt.KeyboardModifier.NoModifier:
            if not event.isAutoRepeat():
                act()
        elif event.key() == Qt.Key.Key_R and held == Qt.KeyboardModifier.ControlModifier:
            self._refresh()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.cover.setGeometry(self.rect())

    def showEvent(self, event: QShowEvent) -> None:
        """Back from another tab, such as a terminal in which the files changed."""
        super().showEvent(event)
        if self.cover.isHidden():
            self._refresh()
        else:
            self.cover.focus_card()

    # The panes.

    def _side(self, pane: Pane) -> Here | There | None:
        """Whose files the pane shows; None while the VM isn't connected."""
        return self._there if pane.remote else self._here

    def _list(self, pane: Pane, folder: bytes, cursor: bytes | None = None) -> None:
        """Shows the folder in the pane once it is listed; if it can't be, says why, and the pane
        stays where it is."""
        self._ask_for(pane, folder, cursor, lambda side: (folder, side.entries(folder)))

    def _list_nearest(self, pane: Pane, folder: bytes, cursor: bytes | None = None) -> None:
        """As `_list`, but the nearest folder that holds this one if it can't be listed, as when it
        is gone."""
        self._ask_for(pane, folder, cursor, lambda side: _nearest(side, folder))

    def _ask_for(
        self,
        pane: Pane,
        folder: bytes,
        cursor: bytes | None,
        find: Callable[[Side], tuple[bytes, list[Entry]]],
    ) -> None:
        side = self._side(pane)
        if side is None:
            return  # listed once the VM is connected
        asked = self._asked.get(pane, 0) + 1
        self._asked[pane] = asked

        def came(found: tuple[bytes, list[Entry]]) -> None:
            if asked != self._asked[pane]:
                return
            pane.show_folder(*found, cursor)
            if not pane.remote:
                self._keep(found[0])

        self._do(lambda: find(side), came)

    def _refresh(self) -> None:
        """Lists both folders again."""
        for pane in (self.left, self.right):
            if pane.folder:
                self._list_nearest(pane, pane.folder)

    def _activate(self, pane: Pane) -> None:
        self.active = pane
        self.setFocusProxy(pane)
        for each in (self.left, self.right):
            each.activate(each is pane)

    def _other(self, pane: Pane) -> Pane:
        return self.left if pane is self.right else self.right

    def _other_pane(self) -> None:
        self._other(self.active).setFocus(Qt.FocusReason.TabFocusReason)

    def _turn(self) -> None:
        """The right pane to the VM, where the left one is, or back to this computer."""
        pane = self.right
        self._asked[pane] = self._asked.get(pane, 0) + 1
        if not pane.remote:
            self._local_folder = pane.folder
        pane.remote = not pane.remote
        pane.clear()
        self._paint_panes()
        if pane.remote:
            self._list(pane, self.left.folder or self._vm_folder)
        else:
            self._list_nearest(pane, self._local_folder or self._last_here())
        pane.setFocus(Qt.FocusReason.OtherFocusReason)

    def _paint_panes(self) -> None:
        for pane in (self.left, self.right):
            if pane.remote:
                pane.belongs_to(self.vm.label, self._home, self._colour)
            else:
                pane.belongs_to("This computer", os.fsencode(Path.home()), None)

    def _last_here(self) -> bytes:
        """Where this computer's pane was last, or else in Downloads, or the home folder."""
        downloads = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        # Qt names ~/Downloads also where there is none, when the user's folders name no other.
        usual = os.fsencode(downloads if os.path.isdir(downloads) else Path.home())
        try:
            last = state.read(self._state_path).files_here
        except StateError as e:
            self._warn(str(e))
            return usual
        return os.fsencode(last) if last and last.startswith("/") else usual

    def _keep(self, folder: bytes) -> None:
        """For the next Files tab, and the next start of Horda."""
        here = os.fsdecode(folder)
        try:
            if state.read(self._state_path).files_here != here:
                state.update(self._state_path, lambda saved: replace(saved, files_here=here))
        except (StateError, OSError) as e:
            logging.getLogger(__name__).warning("the folder isn't kept: %s", e)

    # What the keys do.

    def _ready(self, *panes: Pane) -> bool:
        """Whether something can be done in these panes now: the banner says why not."""
        return all(pane.folder and self._side(pane) is not None for pane in panes)

    def _view(self) -> None:
        pane, entry = self.active, self.active.current
        side = self._side(pane)
        if entry is None or entry.opens or side is None:
            return
        name, path = readable(entry.name), pane.path(entry)

        def came(start: Start) -> None:
            if not self.cover.isHidden():
                return  # late: a copy runs by now, or something is asked, and that card stays
            if start.text is None:
                self._tell(f"{name} is binary", "Horda shows only text.")
                return
            note = "Only its first MiB shows." if start.more else ""
            self._put(Viewer(name, start.text, note, self._uncover))

        self._do(lambda: start_of(side, path), came)

    def _copy(self, move: bool) -> None:
        source, target = self.active, self._other(self.active)
        chosen = source.chosen
        if not chosen or not self._ready(source, target):
            return
        if source.remote and target.remote and source.folder == target.folder:
            self._tell("Both panes show the same folder", "Go to another one in either of them.")
            return
        verb = "Move" if move else "Copy"
        whose = target.who if target.remote else "this computer"
        # Both as the question has them: a listing under way may take a pane elsewhere meanwhile.
        paths, folder = [source.path(each) for each in chosen], target.folder
        self._ask(
            f"{verb} {_what(chosen)} to {whose}?",
            f"Into {target.where}",
            verb,
            lambda: self._copy_now(source, paths, target, folder, move),
        )

    def _copy_now(
        self, source: Pane, paths: list[bytes], target: Pane, folder: bytes, move: bool
    ) -> None:
        origin, destination = self._side(source), self._side(target)
        if origin is None or destination is None:
            return

        def work(job: Job) -> None:
            if isinstance(origin, There) and isinstance(destination, There):
                job.within(destination, paths, folder, move=move)
            else:
                job.across(origin, paths, destination, folder, move=move)

        source.unmark()
        self._run("Moving" if move else "Copying", "moved" if move else "copied", work)

    def _dropped(self, pane: Pane, paths: list[bytes]) -> None:
        """Files from another app, such as Nautilus, onto the VM's pane."""
        there, folder = self._there, pane.folder
        if there is None or not folder or self._job is not None:
            return
        self._run(
            "Copying",
            "copied",
            lambda job: job.across(self._here, paths, there, folder, move=False),
        )

    def _delete(self) -> None:
        pane = self.active
        chosen = pane.chosen
        if not chosen or not self._ready(pane):
            return
        paths = [pane.path(each) for each in chosen]
        if pane.remote:
            title, text = f"Delete {_what(chosen)} in {self.vm.label}?", "Gone for good."
        else:
            title, text = f"Move {_what(chosen)} to the Trash?", "On this computer."

        def go() -> None:
            side = self._side(pane)
            if side is None:
                return
            pane.unmark()
            self._run("Deleting", "deleted", lambda job: job.delete(side, paths))

        self._ask(title, f"{text} From {pane.where}", "Delete", go)

    def _rename(self) -> None:
        pane, entry = self.active, self.active.current
        if entry is None or not self._ready(pane):
            return
        path, before = pane.path(entry), entry.name

        def rename(name: bytes) -> None:
            side, target = self._side(pane), inside(split(path)[0], name)
            if side is None or name == before:
                return

            def work() -> None:
                if side.look(target) is not None:
                    said = f"{readable(name)}: something of this name is there already"
                    raise FilesError(said)
                side.put(path, target)

            self._do(work, lambda _: self._list(pane, pane.folder, name))

        self._ask_name(f"Rename {readable(before)}", before, "Rename", rename)

    def _make_folder(self) -> None:
        pane = self.active
        if not self._ready(pane):
            return
        folder = pane.folder

        def make(name: bytes) -> None:
            side = self._side(pane)
            if side is not None:
                self._do(
                    lambda: side.make_folder(inside(folder, name)),
                    lambda _: self._list(pane, folder, name),
                )

        self._ask_name(f"New folder in {pane.where}", b"", "Make it", make)

    # What covers the panes.

    def _put(self, card: Question | Underway | Viewer) -> None:
        self._page.setEnabled(False)
        self.cover.put(card)

    def _uncover(self) -> None:
        """The panes again, with the keys where they were; but not while another tab is shown, which
        has them, as for `Cover.focus_card`."""
        self._page.setEnabled(True)
        self.cover.clear()
        if self.isVisible():
            self.active.setFocus(Qt.FocusReason.OtherFocusReason)

    def _tell(self, title: str, text: str) -> None:
        self._put(Question(title, text, [("Close", self._uncover)]))

    def _ask(self, title: str, text: str, yes: str, act: Callable[[], None]) -> None:
        def go() -> None:
            self._uncover()
            act()

        self._put(Question(title, text, [(yes, go), ("Cancel", self._uncover)]))

    def _ask_name(self, title: str, name: bytes, yes: str, act: Callable[[bytes], None]) -> None:
        def go() -> None:
            typed = card.name
            self._uncover()
            if not typed:
                return
            if "/" in typed or "\0" in typed or typed in (".", ".."):
                self._tell(f"Nothing can be called {typed}", "A name has no / in it.")
                return
            act(edited(typed))

        card = Question(title, "", [(yes, go), ("Cancel", self._uncover)], name=to_edit(name))
        self._put(card)

    # A copy, a move or a deletion.

    def _run(self, doing: str, done: str, work: Callable[[Job], None]) -> None:
        job, there = Job(partial(self._ask_about, doing)), self._there
        self._job, self._doing = job, doing
        self._put(Underway(f"{doing}…", job.progress, self._stop))

        def ended(error: Exception | None) -> None:
            self._job = self._answers = None
            self._uncover()
            if isinstance(error, Lost) and there is self._there:
                self._lose(error)
            else:
                self._refresh()
            if error is not None and not isinstance(error, FilesError | Stopped | TooMany):
                raise error
            stopped = job.stopped or isinstance(error, Stopped)
            why = "" if stopped or error is None else str(error)
            said = _summary(job.progress, done, why)
            if stopped:
                self._tell("Stopped", said)
            elif why or job.progress.problems or job.progress.links:
                self._tell(f"Not everything was {done}", said)

        self._worker.do(lambda: work(job), lambda _: ended(None), ended)

    def _ask_about(self, doing: str, name: str) -> Answer:
        """On the worker's thread: asks the user about a file that is there, and waits."""
        answers: SimpleQueue[Answer] = SimpleQueue()
        job = self._job
        self._answers = answers
        if job is None or job.stopped:
            return Answer(Choice.STOP)
        self._worker.tell(self._show_conflict, doing, name, answers)
        return answers.get()

    def _show_conflict(self, doing: str, name: str, answers: SimpleQueue[Answer]) -> None:
        job = self._job
        if job is None:
            return

        def answer(choice: Choice) -> None:
            for_all = card.ticked
            self._put(Underway(f"{doing}…", job.progress, self._stop))
            answers.put(Answer(choice, for_all))

        # Skip first, which Enter does: pressed once more than needed, it loses nothing.
        card = Question(
            f"{name} is there already",
            "Replace it?",
            [
                ("Skip", lambda: answer(Choice.SKIP)),
                ("Replace", lambda: answer(Choice.REPLACE)),
                ("Stop", lambda: answer(Choice.STOP)),
            ],
            tick="The same for every other file",
        )
        self._put(card)

    def _stop(self) -> None:
        job = self._job
        if job is not None:
            _end_job(job, self._there, lambda: self._job is not job)

    # The connection.

    def _do(self, work: Callable[[], object], came: Callable[..., None]) -> None:
        """Does the work on the tab's thread. Says why if it fails."""
        there = self._there

        def failed(error: Exception) -> None:
            if isinstance(error, Lost):
                if there is self._there:
                    self._lose(error)
            elif isinstance(error, FilesError):
                self._warn(str(error))
            else:
                raise error

        self._worker.do(work, came, failed)

    def _warn(self, problem: str) -> None:
        self._banner.say(problem)

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice. A copy waits for what
        ssh says."""
        if self._job is None:
            self._failures = 0
            self._connect()

    def _lose(self, error: Exception) -> None:
        """The connection ended: connects again, at once and then less and less often."""
        self._attempt += 1
        attempt = self._attempt
        if self._there is not None:
            if time.monotonic() - self._since > STEADY_SECONDS:
                self._failures = 0
            self._there.stop()
            self._there = None
        seconds = RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
        self._failures += 1
        text = f"{self.vm.label}: {error} Connecting again…"
        self._banner.say(text, "Connect again", self._connect)

        def again() -> None:
            if attempt == self._attempt and not self._closed:
                self._connect()

        QTimer.singleShot(seconds * 1000, self, again)

    def _connect(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        for before in (self._there, self._opening):
            if before is not None:
                before.stop()
        self._there = self._opening = None

        def located(route: ssh.Route, socket: str | None) -> None:
            if attempt != self._attempt:
                return
            if self._vm_folder:
                self._open(route, socket)
                return
            command = ssh.in_sh(shell.whereabouts(self._start_in, self._follow))

            def answered(answer: process.Answer) -> None:
                if attempt != self._attempt:
                    return
                # The VM's word, which goes into SFTP's requests, where no shell reads it.
                places = answer.output.split(b"\0")
                if len(places) != 3 or not all(each.startswith(b"/") for each in places[:2]):
                    problem = answer.error or "it doesn't say where its home folder is"
                    self._lose(Lost(ssh.advice_for_vm(self.vm, route, problem)))
                    return
                self._home, self._vm_folder = places[:2]
                self._open(route, socket)

            process.ask(ssh.in_vm(self.vm, route, command, via=socket), answered)

        def unreachable(problem: str) -> None:
            if attempt == self._attempt:
                self._lose(Lost(problem))

        self._master.reach(located, unreachable)

    def _open(self, route: ssh.Route, socket: str | None) -> None:
        attempt = self._attempt
        there = There(
            ssh.sftp(self.vm, route, via=socket),
            lambda command: ssh.in_vm(self.vm, route, command, via=socket),
        )
        self._opening = there

        def opened(_: None) -> None:
            if attempt != self._attempt:
                return
            self._there, self._opening = there, None
            self._since = time.monotonic()
            self._banner.hide()
            self._paint_panes()
            for pane in (self.left, self.right):
                if pane.remote:
                    self._list_nearest(pane, pane.folder or self._vm_folder)

        def failed(error: Exception) -> None:
            if attempt != self._attempt:
                return
            if not isinstance(error, FilesError):
                raise error
            self._lose(Lost(ssh.advice_for_vm(self.vm, route, str(error))))

        self._worker.do(there.open, opened, failed)


def _end_job(
    job: Job, there: There | None, over: Callable[[], bool], seconds: int = STOP_SECONDS
) -> None:
    """Stops the job, and again each second until it is `over`, as a command may just have been
    starting in the VM; and at the end without the connection, if the VM doesn't answer. It needs no
    widget, as the tab may be closed by then."""
    if over():
        return
    job.stop()
    if there is not None:
        if seconds == 0:
            there.stop()
            return
        there.interrupt()
    QTimer.singleShot(1000, lambda: _end_job(job, there, over, seconds - 1))


def _nearest(side: Side, folder: bytes) -> tuple[bytes, list[Entry]]:
    """The folder, or else the nearest one that holds it and can be listed, with what it holds."""
    while True:
        try:
            return folder, side.entries(folder)
        except Lost:
            raise
        except FilesError:
            if folder == b"/":
                raise
            folder = split(folder)[0]


def _what(chosen: list[Entry]) -> str:
    if len(chosen) == 1:
        return readable(chosen[0].name)
    folders = sum(each.kind is Kind.FOLDER for each in chosen)
    files = len(chosen) - folders
    said = [many(files, "file", "files")] if files else []
    return " and ".join([*said, *([many(folders, "folder", "folders")] if folders else [])])


def _summary(progress: Progress, done: str, why: str) -> str:
    """What a copy came to, where it isn't all that was asked for."""
    files = progress.files
    lines = [] if files is None else [f"{many(files, 'file was', 'files were')} {done}."]
    if why:
        lines.append(why)
    links = progress.links
    if links:
        named = ", ".join(links[:MOST_NAMED]) + (", …" if len(links) > MOST_NAMED else "")
        lines.append(f"{many(len(links), 'link', 'links')} left out: {named}")
    lines += progress.problems[:MOST_NAMED]
    more = len(progress.problems) - MOST_NAMED
    lines += [f"and {more} more"] if more > 0 else []
    return "\n".join(lines) or f"What was {done} by then stays {done}."
