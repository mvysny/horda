"""A tmux session in a VM, in a terminal."""

import logging
import os
import time
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QTimer, Signal, SignalInstance
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import QVBoxLayout, QWidget

from horda import boxes, links, opening, process, shell, ssh
from horda.apps import Apps, browse
from horda.boxes import VM, State
from horda.host import HOST
from horda.master import Master
from horda.terminal import Status
from horda.themes import Theme
from horda.ui.ask_to_end import ask_to_end
from horda.ui.banner import Banner
from horda.ui.qterm_view import QTermView
from horda.ui.terminal_view import TerminalView
from horda.ui.tint import symbolic

RETRY_SECONDS = (0, 1, 2, 5, 10, 30)
"""How long a terminal that lost its connection waits before each try to connect again; the last
one for every further try."""

BOOT_RETRY_SECONDS = 3
"""How long a terminal whose VM boots waits before each try, as a code tab does."""

STEADY_SECONDS = 30
"""How long a connection has to last for the tries to start from the first again."""

MOST_NAMES = 5
"""Of what still runs in a session, how many programs the question to end it names."""

LAZYGIT = Path(__file__).parent / "lazygit-symbolic.svg"
CLAUDE = Path(__file__).parent / "claude-symbolic.svg"

CLAUDE_APP = "claude-code"
"""What Claude Code calls itself when it says what it does, see D_claude."""

PROGRAM_NAMES = {shell.Program.LAZYGIT: "lazygit", shell.Program.CLAUDE: "Claude Code"}
"""What a tab's tooltip calls the program that its session was made for."""


@cache
def terminal_icon() -> QIcon:
    """Adwaita's only terminal icon, among its legacy ones, which version 51 still has; in the
    colour of the window's text, see `close_icon`."""
    return symbolic(QIcon.fromTheme("utilities-terminal-symbolic").pixmap(32, 32))


@cache
def lazygit_icon() -> QIcon:
    """Horda's own, as Adwaita has none for git: a branch, in the colour of the window's text."""
    return symbolic(QIcon(str(LAZYGIT)).pixmap(32, 32))


@cache
def claude_icon() -> QIcon:
    """Horda's own: an asterisk, as Claude Code's title has, in the colour of the window's text."""
    return symbolic(QIcon(str(CLAUDE)).pixmap(32, 32))


class TerminalWidget(Protocol):
    """What a TerminalTab needs of the widget that draws its terminal, a QTermView or a
    TerminalView, see D_qtermwidget: mypy checks that each has all of it, as each does it its own
    way. Each signal and method is as TerminalView's."""

    @property
    def exited(self) -> SignalInstance: ...
    @property
    def rang(self) -> SignalInstance: ...
    @property
    def titled(self) -> SignalInstance: ...
    @property
    def followed(self) -> SignalInstance: ...
    @property
    def pointed(self) -> SignalInstance: ...
    @property
    def dropped(self) -> SignalInstance: ...
    @property
    def reported(self) -> SignalInstance: ...
    @property
    def outdated(self) -> SignalInstance: ...
    @property
    def running(self) -> bool: ...
    @property
    def title(self) -> str: ...
    @property
    def status(self) -> Status | None: ...
    @property
    def at_line_start(self) -> bool: ...
    def text(self) -> str: ...
    def start(self, argv: list[str]) -> None: ...
    def hold_keys(self) -> None: ...
    def drop_keys(self) -> None: ...
    def feed(self, data: bytes) -> None: ...
    def reset(self) -> None: ...
    def hang_up(self) -> None: ...
    def stop(self) -> None: ...
    def set_theme(self, theme: Theme) -> None: ...
    def set_font(self, description: str) -> None: ...
    def zoom(self, level: float) -> None: ...


class TerminalTab(QWidget):
    """A tmux session in the VM, as `ssh -t web tmux attach` in a terminal shows it: a new one,
    whose login shell starts in `folder`, or where the shell of the terminal marked `follow` is; or
    the session that the VM listed, `listed`, which started in `folder`. With a `program`, the new
    session runs lazygit or Claude Code there instead of the shell, see D_lazygit and D_claude. A
    new session keeps `group`, the folder of the group of tabs it opens in, see shell.create. It
    goes through `master`, the connection to the VM that its terminals share, which the tab holds
    while it is open, as it does the VM's `apps`.

    What is typed before the first connection's ssh runs waits for it in the terminal's pty.

    In a VM that is off, the tab starts the VM, and says that it boots until it answers, as a
    code tab does; what is typed meanwhile is dropped, as whenever the tab says that it connects.

    The session outlives the connection: a lost one connects again by itself, at once and then
    less and less often, and so does each terminal when this computer wakes up. `ended` says that
    the session ended, and the tab should close; closing it ends the session, see `end`. Closing
    Horda only detaches. `told` says what the window should show: that the session may go on as
    the tab closes, or why a link didn't open. `rang` says that a program in the session rang the
    bell, as an agent that waits for the user does, see D_bell. `reported` says what the program
    in the session says it does, as Claude Code says that it works, waits or is done, a Status, or
    None; `outdated` that the VM's tmux passes on nothing of it. See D_program_status.

    What the VM prints drives the terminal, as in any terminal, and its title, the title of the
    session's pane as tmux passes it on, goes to `titled` and `title`; see D_terminal_escapes. A web
    address that it shows opens in the normal browser on Shift+click; one of an app in the VM,
    such as `http://localhost:5173/`, at a port forwarded to it, see D_terminal_links. The path of a
    file in the VM goes to `opens` on Shift+click, as an opening.File from the root, once the VM
    said that the file is there, see D_open_paths.

    With `qtermwidget`, qtermwidget draws the terminal, a QTermView; else, or if it can't draw here,
    Horda's own, a TerminalView, and `fallback` says why. See D_qtermwidget.
    """

    ended = Signal()
    told = Signal(str)
    opens = Signal(object)
    rang = Signal()
    titled = Signal(str)
    reported = Signal(object)
    outdated = Signal()

    def __init__(
        self,
        vm: VM,
        folder: str,
        master: Master,
        apps: Apps,
        follow: str | None = None,
        listed: shell.Session | None = None,
        program: shell.Program | None = None,
        *,
        group: str = "",
        qtermwidget: bool,
    ) -> None:
        super().__init__()
        self.vm = vm
        """The VM as it was when the tab opened, but running once the tab started it."""
        self._booting = False
        """The tab started the VM, which hasn't answered since."""
        self._group = group
        self._master = master
        self._apps = apps
        self.folder = folder
        """Where the shell started, as the VM said: below the home folder, or from the root if it
        starts with `/`."""
        self.mark: str | None = shell.new_mark() if listed is None else listed.mark
        """What marks the session's shell, see `shell.create`; None in one made by hand."""
        self.program = program if listed is None else listed.program
        """What the session runs rather than a shell, if anything."""
        if listed is not None:
            self._session = listed.target
        else:
            self._session = shell.own(self.mark or "", self.program)
        self._created = listed is not None
        self._follow = follow
        self._since = 0.0
        """When ssh started, by time.monotonic()."""
        self._attempt = 0
        """Counted up when a connection starts or the tab closes; what is under way is dropped."""
        self._failures = 0
        """The tries to connect again since the connection last held."""
        self._lost = False
        """The connection was lost, and the tab connects again by itself."""
        self._again = False
        """ssh was told to end so that the tab connects again."""
        self._over = False
        """The session ended, or is gone: nothing is left to end."""
        self._ending = False
        """The user closes the tab, and the session is being ended."""
        self._closed = False
        """The tab or the window was closed."""

        self._banner = Banner()
        self.fallback: str | None = None
        """Why qtermwidget doesn't draw the terminal, though it should; None if it does, or
        shouldn't."""
        view: QTermView | TerminalView
        try:
            view = QTermView() if qtermwidget else TerminalView()
        except RuntimeError as e:
            logging.getLogger(__name__).warning("qtermwidget can't draw the terminal: %s", e)
            self.fallback = str(e)
            view = TerminalView()
        self._terminal: TerminalWidget = view
        self._terminal.exited.connect(self._ended)
        self._terminal.rang.connect(self.rang)
        self._terminal.titled.connect(self.titled)
        self._terminal.reported.connect(self.reported)
        self._terminal.outdated.connect(self.outdated)
        self._terminal.followed.connect(self._open_link)
        self._terminal.pointed.connect(self._find_file)
        self._terminal.dropped.connect(self._dropped)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self._banner)
        whole.addWidget(view, 1)
        # Also when coming back from another tab.
        self.setFocusProxy(view)

        self._let_go = master.hold()
        self._let_apps_go = apps.hold()
        self._unwatch = HOST.watch_wake(self._woken)
        if vm.state is not State.OFF:
            self._wait_for_keys()
        self._connect()

    @property
    def where(self) -> str:
        """`folder` as the user reads it: `~/work/shop`, `/srv` or `~`."""
        if self.folder.startswith("/"):
            return self.folder
        return f"~/{self.folder}" if self.folder else "~"

    @property
    def name(self) -> str:
        """The folder's own name, as its tab shows it: `shop`, `srv`, `~` or `/`."""
        return self.where.rsplit("/", 1)[-1] or "/"

    @property
    def tab_title(self) -> str:
        """What the tab's own tab says until the program sets a title, see `titles_change`: the
        folder's own name; nothing for lazygit's, whose tab has its icon alone."""
        return "" if self.program is shell.Program.LAZYGIT else self.name

    @property
    def tab_tooltip(self) -> str:
        """The VM and the folder, as the tab's tooltip says them, and the program its session was
        made for, if any."""
        named = PROGRAM_NAMES.get(self.program) if self.program is not None else None
        return f"{self.vm.label} · {self.where}" + (f" · {named}" if named else "")

    @property
    def tab_icon(self) -> QIcon:
        """lazygit's or Claude Code's for a session made for it; else Claude Code's while the
        program in the session says it is Claude Code, and a terminal's. See D_claude."""
        if self.program is shell.Program.LAZYGIT:
            return lazygit_icon()
        status = self.status
        claude = status is not None and status.app == CLAUDE_APP
        return claude_icon() if self.program is shell.Program.CLAUDE or claude else terminal_icon()

    @property
    def titles_change(self) -> bool:
        """Whether the tab's tab shows the title that the program sets, see `titled`: all but
        lazygit's."""
        return self.program is not shell.Program.LAZYGIT

    @property
    def title(self) -> str:
        """The terminal's title, as the program in the session set it: plain text, the VM's."""
        return self._terminal.title

    @property
    def status(self) -> Status | None:
        """What the program in the session said it does last, see `reported`."""
        return self._terminal.status

    @property
    def session(self) -> str:
        """The target of its tmux session, as `shell.end` takes it."""
        return self._session

    def shows(self, session: shell.Session) -> bool:
        """Whether this is the tab of a session that the VM listed."""
        return self._session in (session.target, f"={session.name}")

    def text(self) -> str:
        """What the terminal shows."""
        return self._terminal.text()

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        self._terminal.zoom(level)

    def set_theme(self, theme: Theme) -> None:
        """Paints the terminal in the theme's colours."""
        self._terminal.set_theme(theme)

    def set_font(self, font: str) -> None:
        """As Pango describes it, such as `DejaVu Sans Mono 11`."""
        self._terminal.set_font(font)

    def end(self, done: Callable[[bool], None]) -> None:
        """The user closes the tab: ends the session, but asks first if something other than its
        shell runs in it. `done` gets whether the tab may close.

        If the VM can't be reached, the tab closes all the same, and `told` says that the session
        may still run.
        """
        if self._ending:
            return
        if self._over or not self._created:
            done(True)
            return
        self._ending = True
        self._end(False, done)

    def closeEvent(self, event: QCloseEvent) -> None:
        """The tab or the window was closed: ssh ends, attached to the session or not."""
        self._closed = True
        self._attempt += 1
        self._unwatch()
        self._unwatch = lambda: None
        self._terminal.stop()
        # After ssh: the last terminal ends the VM's master, which would end ssh as a lost one.
        self._let_go()
        self._let_go = lambda: None
        self._let_apps_go()
        event.accept()

    def _end(self, whatever_runs: bool, done: Callable[[bool], None]) -> None:
        def located(route: ssh.Route, socket: str | None) -> None:
            ending = ssh.in_sh(shell.end(self._session, whatever_runs))
            command = ssh.in_vm(self.vm, route, ending, via=socket)
            process.ask(command, answered, fine=(0, shell.RUNNING))

        def answered(answer: process.Answer) -> None:
            if self._closed:
                return  # the window was closed meanwhile
            if answer.error is not None:
                failed(answer.error)
            elif answer.status == shell.RUNNING:
                self._ask(answer.output.decode(errors="replace").splitlines(), done)
            else:
                self._over = True
                done(True)

        def failed(problem: str) -> None:
            if self._closed:
                return
            vm = self.vm.label
            self.told.emit(
                f"Horda couldn't end the session in {vm}, which may still run: {problem}"
            )
            self._over = True
            done(True)

        self._master.reach(located, failed)

    def _open_link(self, address: str) -> None:
        """A link that the user Shift+clicked, in the normal browser; one of an app in the VM, at a
        port forwarded to it. The address is the VM's, see D_terminal_links. A file's is never this
        computer's: it is looked for in the VM."""
        if address.startswith("file:"):
            self._find_file((address,))
            return
        app = links.local_app(address)
        if app is None:
            browse(address, self._warn)
            return
        scheme, port, rest = app
        self._apps.open(port, rest, self._warn, scheme)

    def _find_file(self, texts: tuple[str, ...]) -> None:
        """Asks the VM which of these texts, the VM's too, names a file that is there, and hands
        that to `opens`; says so if none does. A relative one is looked for in the folder that the
        program in front is in, then in the project's, the group's, and in where the shell
        started, see D_open_paths."""
        vm = self.vm.label
        files = opening.readings(texts)
        folders = [self._group, self.folder] if self._group else [self.folder]
        command = opening.find_command(files, folders, shell.pane_folder(self._session))

        def answered(answer: process.Answer) -> None:
            if self._closed:
                return
            if answer.status == opening.NO_FILE:
                # As the line clicked has it, without what may have wrapped onto the next.
                self._warn(f"There is no file {texts[-1]} in {vm}")
                return
            try:
                if answer.error is not None:
                    raise ValueError(answer.error)
                found = opening.parse_found(files, answer.output)
            except ValueError as e:
                self._warn(f"Horda couldn't look for {texts[-1]} in {vm}: {e}")
                return
            self.opens.emit(found)

        self._master.ask(command, answered, fine=(0, opening.NO_FILE))

    def _warn(self, problem: str) -> None:
        """Says it in the window, unless the tab was closed meanwhile."""
        if not self._closed:
            self.told.emit(problem)

    def _dropped(self) -> None:
        self._warn(
            f"The terminal in {self.vm.label} reads nothing of what is typed, so Horda dropped"
            " some of it"
        )

    def _ask(self, running: list[str], done: Callable[[bool], None]) -> None:
        """Whether to end the session all the same. The names are the VM's: plain text."""
        names = list(dict.fromkeys(running))
        listed = ", ".join(names[:MOST_NAMES]) + (", …" if len(names) > MOST_NAMES else "")

        def chosen(end: bool) -> None:
            if self._closed:
                return
            if end:
                self._end(True, done)
                return
            self._ending = False
            done(False)
            if not self._terminal.running and not self._lost:
                self._connect()  # the session may have ended meanwhile, or ssh lost it

        question = f"End the session in {self.vm.label}?"
        ask_to_end(self, question, f"Still running: {listed}", "End the session", chosen)

    def _wait_for_keys(self) -> None:
        """Gives the terminal its pty before ssh runs, so that the keys typed meanwhile wait there
        and reach the shell; not echoed, as the shell shows them once it has them. Only until the
        first try fails: on later ones, what is typed while the tab says it connects again would
        run once it did."""
        try:
            self._terminal.hold_keys()
        except OSError as e:
            logging.getLogger(__name__).warning("keys typed ahead are lost: %s", e)

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._ending:
            return
        if self._terminal.running:
            self._again = True
            self._terminal.hang_up()
        elif self._lost:
            self._failures = 0
            self._connect()

    def _start_vm(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        label = self.vm.label

        def started(answer: process.Answer) -> None:
            if attempt != self._attempt:
                return  # the tab was closed meanwhile
            if answer.error is not None:
                self._say(f"{label} didn't start: {answer.error}", button="Try again")
                return
            self.vm = replace(self.vm, state=State.RUNNING)
            self._booting = True
            self._banner.say(f"{label} is booting up…", None)
            self._connect()

        self._say(f"Starting {label}…", None)
        process.ask(ssh.on_box(self.vm.box, boxes.start_command(self.vm)), started)

    def _connect(self) -> None:
        if self.vm.state is State.OFF:
            self._start_vm()
            return
        self._attempt += 1
        attempt = self._attempt
        self._lost = self._again = False
        if not self._booting:
            self._banner.hide()
        # A lost connection leaves a hidden cursor and the mouse sent to tmux, which the reset puts
        # right. What the screen shows stays: should the session be gone, its last words are still
        # there to read; once attached, tmux draws it all again.
        self._terminal.reset()

        def located(route: ssh.Route, socket: str | None) -> None:
            if attempt != self._attempt:
                return
            if self._created:
                self._start(route, socket)
            else:
                self._create(route, socket)

        def lost(problem: str) -> None:
            if attempt == self._attempt:
                self._unreached(problem)

        self._master.reach(located, lost)

    def _create(self, route: ssh.Route, socket: str | None) -> None:
        attempt = self._attempt
        assert self.mark is not None
        command = shell.create(self.folder, self._follow, self.mark, self.program, self._group)

        def answered(answer: process.Answer) -> None:
            if attempt != self._attempt:
                return
            problem = answer.error and ssh.advice_for_vm(self.vm, route, answer.error)
            if problem and answer.status in (ssh.FAILED, None):
                self._unreached(problem)
                return
            self._booting = False
            if answer.status == shell.NO_TMUX:
                self._say(f"{self.vm.label} has no tmux, which Horda's terminals need.")
            elif answer.status == shell.NO_PROGRAM and self.program is not None:
                word = self.program.value
                said = f"{self.vm.label} has no {word} where its login shell looks."
                self._say(said, button="Try again")
            elif problem:
                self._say(f"{self.vm.label}: {problem}")
            else:
                self._created = True
                self._banner.hide()
                self._start(route, socket)

        process.ask(ssh.in_vm(self.vm, route, ssh.in_sh(command), via=socket), answered)

    def _start(self, route: ssh.Route, socket: str | None) -> None:
        """ssh in the pty that holds the keys typed ahead, if it still does, or in a new one."""
        # Below what an earlier connection left, if anything. Horda's own text, never the VM's.
        if not self._terminal.at_line_start:
            self._terminal.feed(b"\r\n")
        argv = ssh.login(self.vm, route, shell.attach(self._session), via=socket)
        try:
            self._terminal.start(argv)
        except OSError as e:
            self._say(f"ssh doesn't start: {e}")
            return
        self._since = time.monotonic()

    def _ended(self, status: int) -> None:
        """`status` is as waitpid() gives it."""
        if self._closed or self._ending:
            return  # the tab is closing, which ended ssh, or ends the session
        if self._again:
            self._connect()
            return
        code = os.waitstatus_to_exitcode(status)
        label = self.vm.label
        if code == 0:
            self._over = True
            self.ended.emit()
        elif code == shell.DETACHED:
            self._say(f"Detached from the session in {label}, which goes on.")
        elif code == shell.GONE:
            self._over = True
            self._say(f"The session in {label} is gone, as after a restart of {label}.", None)
        elif code == shell.TMUX_FAILED:
            self._say(f"tmux in {label} couldn't attach to the session, see above.")
        else:
            if time.monotonic() - self._since > STEADY_SECONDS:
                self._failures = 0
            self._say(f"The connection to {label} ended.", retry=True)

    def _unreached(self, problem: str) -> None:
        """The VM can't be reached: says so, and tries again by itself. While it boots, why not is
        said too, as it might never answer: such as an unknown key."""
        if not self._booting:
            self._say(f"{self.vm.label}: {problem}", retry=True)
            return
        self._say(f"{self.vm.label} is booting up…\n{problem}", None)
        self._lost = True
        self._try_in(BOOT_RETRY_SECONDS)

    def _say(self, problem: str, button: str | None = "Connect again", retry: bool = False) -> None:
        """Shows the problem, and a button that connects again; with `retry`, connects again later
        by itself. Horda's own words, in the banner rather than in the terminal, where an error
        that quotes the VM would be read as escape sequences, see D_terminal_escapes."""
        self._terminal.drop_keys()
        text = problem + (" Connecting again…" if retry else "")
        self._banner.say(text, button, self._connect if button is not None else None)
        if retry:
            self._lost = True
            self._retry()

    def _retry(self) -> None:
        seconds = RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
        self._failures += 1
        self._try_in(seconds)

    def _try_in(self, seconds: int) -> None:
        attempt = self._attempt

        def again() -> None:
            if attempt == self._attempt and not self._closed:
                self._connect()

        QTimer.singleShot(seconds * 1000, self, again)
