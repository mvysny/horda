"""A tmux session in a VM, in a terminal."""

import logging
import os
import signal
import termios
import time
from collections.abc import Callable

from gi.repository import Adw, Gio, GLib, Gtk, Pango, Vte

from horda import process, shell, ssh, wake
from horda.boxes import VM
from horda.master import Master
from horda.themes import Theme
from horda.ui.theme_list import paint

RETRY_SECONDS = (0, 1, 2, 5, 10, 30)
"""How long a terminal that lost its connection waits before each try to connect again; the last
one for every further try."""

STEADY_SECONDS = 30
"""How long a connection has to last for the tries to start from the first again."""

MOST_NAMES = 5
"""Of what still runs in a session, how many programs the question to end it names."""


def _vte_scales_touchpad() -> bool:
    """Whether VTE itself makes a touchpad's pixels into clicks of the wheel, one for each cell's
    height: from 0.84.4 on, and among the development releases from 0.85.1. See
    R_touchpad_scrolling."""
    version = (Vte.get_major_version(), Vte.get_minor_version(), Vte.get_micro_version())
    return version >= (0, 85, 1) or (0, 84, 4) <= version < (0, 85, 0)


def _scroll_by_clicks(terminal: Vte.Terminal) -> None:
    """Has GTK give VTE a touchpad's scroll as clicks of the wheel, one for every 10 px. Older VTEs
    take each pixel for a click: 20 px would scroll tmux back 100 lines, now 5. A click of the
    wheel stays one. See R_touchpad_scrolling."""
    # GTK keeps this list up to date, at a cost, only for as long as it lives.
    controllers = terminal.observe_controllers()
    for i in range(controllers.get_n_items()):
        controller = controllers.get_item(i)
        if isinstance(controller, Gtk.EventControllerScroll):
            controller.set_flags(controller.get_flags() | Gtk.EventControllerScrollFlags.DISCRETE)


class TerminalTab(Gtk.Box):
    """A tmux session in the VM, as `ssh -t web tmux attach` in a terminal shows it: a new one,
    whose login shell starts in `folder`, or where the shell of the terminal marked `follow` is; or
    the session that the VM listed, `listed`, which started in `folder`. With `lazygit`, the new
    session runs lazygit there instead of the shell, see D_lazygit. It goes through `master`, the
    connection to the VM that its terminals share, which the tab holds while it is open.

    What is typed before the first connection's ssh runs waits for it, see `_wait_for_keys`.

    The session outlives the connection: a lost one connects again by itself, at once and then
    less and less often, and so does each terminal when this computer wakes up. The tab closes once
    the session ends; closing it ends the session, see `end`. Closing Horda only detaches.

    What the VM prints drives the terminal, as in any terminal; see D_terminal_escapes.
    """

    def __init__(
        self,
        vm: VM,
        folder: str,
        master: Master,
        follow: str | None = None,
        listed: shell.Session | None = None,
        lazygit: bool = False,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.vm = vm
        self._master = master
        self._let_go: Callable[[], None] = lambda: None
        self.folder = folder
        """Where the shell started, as the VM said: below the home folder, or from the root if it
        starts with `/`."""
        self.mark: str | None = shell.new_mark() if listed is None else listed.mark
        """What marks the session's shell, see `shell.create`; None in one made by hand."""
        self.lazygit = lazygit if listed is None else listed.lazygit
        """Whether the session runs lazygit rather than a shell."""
        if listed is not None:
            self._session = listed.target
        else:
            self._session = shell.own(self.mark or "", self.lazygit)
        self._created = listed is not None
        self._follow = follow
        self._pid: int | None = None
        self._started = False
        """Whether ssh ran in the tab, for its first connection or a later one."""
        self._waiting_keys: Vte.Pty | None = None
        """The pty that holds what is typed until the first connection's ssh runs in it."""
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
        self._unwatch: Callable[[], None] = lambda: None

        self._banner = Adw.Banner(use_markup=False)
        self._banner.connect("button-clicked", lambda _: self._connect())
        # GNOME Terminal's scrolling, and as much to scroll back through.
        self._terminal = Vte.Terminal(
            vexpand=True, scrollback_lines=10_000, scroll_on_output=False, scroll_on_keystroke=True
        )
        if not _vte_scales_touchpad():
            _scroll_by_clicks(self._terminal)
        self._terminal.connect("child-exited", lambda _, status: self._ended(status))
        self.append(self._banner)
        self.append(self._terminal)

        # Before the terminal, which would send them on to the shell as Ctrl+C and Ctrl+V.
        keys = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        for trigger, act in (
            ("<Control><Shift>c", lambda: self._terminal.copy_clipboard_format(Vte.Format.TEXT)),
            ("<Control><Shift>v", self._terminal.paste_clipboard),
        ):
            action = Gtk.CallbackAction.new(lambda *_, act=act: act() or True)
            keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trigger), action))
        self.add_controller(keys)
        # Also when coming back from another tab.
        self.connect("map", lambda _: self._terminal.grab_focus())
        self.connect("realize", lambda _: self._realized())
        self.connect("unrealize", lambda _: self._close())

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

    def shows(self, session: shell.Session) -> bool:
        """Whether this is the tab of a session that the VM listed."""
        return self._session in (session.target, f"={session.name}")

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        self._terminal.set_font_scale(level)

    def set_theme(self, theme: Theme) -> None:
        """Paints the terminal in the theme's colours."""
        paint(self._terminal, theme)

    def set_font(self, font: str) -> None:
        """As Pango describes it, such as `DejaVu Sans Mono 11`."""
        self._terminal.set_font(Pango.FontDescription.from_string(font))

    def end(self, done: Callable[[bool], None]) -> None:
        """The user closes the tab: ends the session, but asks first if something other than its
        shell runs in it. `done` gets whether the tab may close.

        If the VM can't be reached, the tab closes all the same, and the window says that the
        session may still run.
        """
        if self._ending:
            return
        if self._over or not self._created:
            done(True)
            return
        self._ending = True
        self._end(False, done)

    def _end(self, whatever_runs: bool, done: Callable[[bool], None]) -> None:
        def located(route: ssh.Route, socket: str | None) -> None:
            ending = ssh.in_sh(shell.end(self._session, whatever_runs))
            command = ssh.in_vm(self.vm, route, ending, via=socket)
            process.ask(command, answered, fine=(0, shell.RUNNING))

        def answered(answer: process.Answer) -> None:
            if not self.get_realized():
                return  # the window was closed meanwhile
            if answer.error is not None:
                failed(answer.error)
            elif answer.status == shell.RUNNING:
                self._ask(answer.output.decode(errors="replace").splitlines(), done)
            else:
                self._over = True
                done(True)

        def failed(problem: str) -> None:
            if not self.get_realized():
                return
            # Before the tab closes, and isn't in the window any more.
            overlay = self.get_ancestor(Adw.ToastOverlay)
            if overlay is not None:
                said = f"Horda couldn't end the session in {self.vm.label}, which may still run: "
                overlay.add_toast(Adw.Toast(title=said + problem, use_markup=False, timeout=0))
            self._over = True
            done(True)

        self._master.reach(located, failed)

    def _ask(self, running: list[str], done: Callable[[bool], None]) -> None:
        """Whether to end the session all the same. The names are the VM's: plain text."""
        names = list(dict.fromkeys(running))
        listed = ", ".join(names[:MOST_NAMES]) + (", …" if len(names) > MOST_NAMES else "")
        dialog = Adw.AlertDialog(
            heading=f"End the session in {self.vm.label}?", body=f"Still running: {listed}"
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("end", "End the session")
        dialog.set_response_appearance("end", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def chosen(dialog: Adw.AlertDialog, result: Gio.AsyncResult) -> None:
            if dialog.choose_finish(result) == "end":
                self._end(True, done)
                return
            self._ending = False
            done(False)
            if self._pid is None and not self._lost:
                self._connect()  # the session may have ended meanwhile, or ssh lost it

        dialog.choose(self, None, chosen)

    def _realized(self) -> None:
        self._let_go = self._master.hold()
        self._unwatch = wake.watch(self._woken)
        if not self._started:
            self._wait_for_keys()
        self._connect()

    def _wait_for_keys(self) -> None:
        """Gives the terminal its pty before ssh runs, so that the keys typed meanwhile wait there
        and reach the shell, rather than being dropped (R_vte); not echoed, as the shell shows them
        once it has them. Only until the first try fails: on later ones, what is typed while the
        tab says it connects again would run once it did."""
        try:
            pty = self._terminal.pty_new_sync(Vte.PtyFlags.DEFAULT, None)
        except GLib.Error as e:
            logging.getLogger(__name__).warning("keys typed ahead are lost: %s", e.message)
            return  # spawn_async makes one, as for a later connection
        try:
            modes = termios.tcgetattr(pty.get_fd())
            modes[3] &= ~termios.ECHO
            termios.tcsetattr(pty.get_fd(), termios.TCSANOW, modes)
        except termios.error as e:
            logging.getLogger(__name__).info("keys typed ahead show twice: %s", e)
        self._terminal.set_pty(pty)
        self._waiting_keys = pty

    def _drop_keys(self) -> None:
        """The next connection's ssh runs in a pty of its own, and what this one holds, also what is
        typed into it meanwhile, goes with it. Not `set_pty(None)`, which crashes VTE 0.84.1."""
        self._waiting_keys = None

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._ending:
            return
        if self._pid is not None:
            self._again = True
            os.kill(self._pid, signal.SIGHUP)
        elif self._lost:
            self._failures = 0
            self._connect()

    def _connect(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        self._lost = self._again = False
        self._banner.set_revealed(False)
        # A lost connection leaves a hidden cursor and the mouse sent to tmux, which the reset puts
        # right; and tmux's screen of its own, which it keeps (R_vte). There the session's last
        # words stay readable, should it be gone; once attached, tmux draws it all again.
        self._terminal.reset(False, False)

        def located(route: ssh.Route, socket: str | None) -> None:
            if attempt != self._attempt:
                return
            if self._created:
                self._start(route, socket)
            else:
                self._create(route, socket)

        def lost(problem: str) -> None:
            if attempt == self._attempt:
                self._say(f"{self.vm.label}: {problem}", retry=True)

        self._master.reach(located, lost)

    def _create(self, route: ssh.Route, socket: str | None) -> None:
        attempt = self._attempt
        assert self.mark is not None
        command = shell.create(self.folder, self._follow, self.mark, self.lazygit)

        def answered(answer: process.Answer) -> None:
            if attempt != self._attempt:
                return
            if answer.status == shell.NO_TMUX:
                self._say(f"{self.vm.label} has no tmux, which Horda's terminals need.")
            elif answer.status == shell.NO_LAZYGIT:
                said = f"{self.vm.label} has no lazygit where its login shell looks."
                self._say(said, button="Try again")
            elif answer.error is not None:
                problem = ssh.advice_for_vm(self.vm, route, answer.error)
                self._say(f"{self.vm.label}: {problem}", retry=answer.status in (ssh.FAILED, None))
            else:
                self._created = True
                self._start(route, socket)

        process.ask(ssh.in_vm(self.vm, route, ssh.in_sh(command), via=socket), answered)

    def _start(self, route: ssh.Route, socket: str | None) -> None:
        attempt = self._attempt

        def started(terminal: Vte.Terminal, pid: int, error: GLib.Error | None, *_: object) -> None:
            if error is not None:
                self._say(f"ssh doesn't start: {error.message}")
            elif attempt != self._attempt:
                os.kill(pid, signal.SIGHUP)  # the tab was closed meanwhile
            else:
                self._pid = pid
                self._since = time.monotonic()

        def spawned(pty: Vte.Pty, result: Gio.AsyncResult, *_: object) -> None:
            """In the pty that holds the keys typed ahead: as spawn_async, which makes its own."""
            try:
                _, pid = pty.spawn_finish(result)
            except GLib.Error as e:
                started(self._terminal, -1, e)
                return
            self._terminal.watch_child(pid)
            started(self._terminal, pid, None)

        # Below what an earlier connection left, if anything. Horda's own text, never the VM's.
        if self._terminal.get_cursor_position()[0] > 0:
            self._terminal.feed(b"\r\n")
        argv = ssh.login(self.vm, route, shell.attach(self._session), via=socket)
        self._started = True
        if self._waiting_keys is not None:
            pty, self._waiting_keys = self._waiting_keys, None
            pty.spawn_async(
                None, argv, None, GLib.SpawnFlags.SEARCH_PATH, None, None, -1, None, spawned, None
            )  # fmt: skip
            return
        self._terminal.spawn_async(
            Vte.PtyFlags.DEFAULT, None, argv, None, GLib.SpawnFlags.SEARCH_PATH,
            None, None, -1, None, started, None,
        )  # fmt: skip

    def _ended(self, status: int) -> None:
        """`status` is as waitpid() gives it, see R_vte."""
        self._pid = None
        if not self.get_realized() or self._ending:
            return  # the tab is closing, which ended ssh, or ends the session
        if self._again:
            self._connect()
            return
        code = os.waitstatus_to_exitcode(status)
        label = self.vm.label
        if code == 0:
            self._over = True
            view = self.get_ancestor(Adw.TabView)
            if view is not None:
                view.close_page(view.get_page(self))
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

    def _say(self, problem: str, button: str | None = "Connect again", retry: bool = False) -> None:
        """Shows the problem; with `retry`, connects again later by itself."""
        self._drop_keys()
        self._banner.set_title(problem + (" Connecting again…" if retry else ""))
        self._banner.set_button_label(button)
        self._banner.set_revealed(True)
        if retry:
            self._lost = True
            self._retry()

    def _retry(self) -> None:
        attempt = self._attempt
        seconds = RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
        self._failures += 1

        def again() -> bool:
            if attempt == self._attempt and self.get_realized():
                self._connect()
            return False

        GLib.timeout_add(seconds * 1000, again)

    def _close(self) -> None:
        """The tab or the window was closed. Python may hold the terminal for a long time yet, and
        ssh would go on running, attached to the session."""
        self._attempt += 1
        self._unwatch()
        self._unwatch = lambda: None
        self._drop_keys()
        self._hang_up()
        # After ssh: the last terminal ends the VM's master, which would end ssh as a lost one.
        self._let_go()
        self._let_go = lambda: None

    def _hang_up(self) -> None:
        if self._pid is None:
            return
        pid, self._pid = self._pid, None
        try:
            os.kill(pid, signal.SIGHUP)
        except ProcessLookupError:
            return  # ssh ended a moment ago; VTE tells of it once it has shown what ssh said last
