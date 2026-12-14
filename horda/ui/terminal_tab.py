"""A login shell in a VM, in a terminal."""

import os
import signal

from gi.repository import Adw, Gio, GLib, Gtk, Pango, Vte

from horda import shell, ssh
from horda.boxes import VM

FAILED = 255
"""ssh's exit status when it fails itself, or loses the connection; any other is the shell's."""


class TerminalTab(Gtk.Box):
    """ssh into the VM, as `ssh web` in a terminal would, and the login shell in `folder`; or where
    the shell of the terminal marked `follow` is, if it still runs.

    The tab closes once the shell ends. If ssh fails, it stays with what ssh said, and can connect
    again. Nothing outlives the tab: closing it, or Horda, ends ssh and the shell with it.

    What the VM prints drives the terminal, as in any terminal; see D_terminal_escapes.
    """

    def __init__(self, vm: VM, folder: str, follow: str | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.vm = vm
        self.folder = folder
        """Where the shell starts, as the VM said: below the home folder, or from the root if it
        starts with `/`."""
        self.mark: str | None = None
        """What marks the shell of the latest connection, see `shell.start`."""
        self._follow = follow
        self._pid: int | None = None
        self._attempt = 0
        """Counted up when a connection starts or the tab closes; what is under way is dropped."""

        self._banner = Adw.Banner(use_markup=False, button_label="Connect again")
        self._banner.connect("button-clicked", lambda _: self._connect())
        # GNOME Terminal's scrolling, and as much to scroll back through.
        self._terminal = Vte.Terminal(
            vexpand=True, scrollback_lines=10_000, scroll_on_output=False, scroll_on_keystroke=True
        )
        self._terminal.connect("child-exited", lambda _, status: self._ended(status))
        font = _monospace_font()
        if font is not None:
            self._terminal.set_font(Pango.FontDescription.from_string(font))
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
        self.connect("realize", lambda _: self._connect())
        self.connect("unrealize", lambda _: self._close())

    @property
    def where(self) -> str:
        """`folder` as the user reads it: `~/work/shop`, `/srv` or `~`."""
        if self.folder.startswith("/"):
            return self.folder
        return f"~/{self.folder}" if self.folder else "~"

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        self._terminal.set_font_scale(level)

    def _connect(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        self._banner.set_revealed(False)
        # As new, but for what an earlier connection left to read: its editor may have left a screen
        # of its own, a hidden cursor and the mouse sent to it. The reset keeps that screen, so this
        # sends what the editor would on its way out (R_vte). Taken in by the time the address is
        # there, and `_start` looks where the cursor is.
        self._terminal.reset(False, False)
        self._terminal.feed(b"\x1b[?1049l")

        def located(address: str) -> None:
            if attempt == self._attempt:
                self._start(address)

        def lost(problem: str) -> None:
            if attempt == self._attempt:
                self._say(f"{self.vm.label}: {problem}")

        ssh.locate(self.vm, located, lost)

    def _start(self, address: str) -> None:
        attempt = self._attempt

        def started(terminal: Vte.Terminal, pid: int, error: GLib.Error | None, *_: object) -> None:
            if error is not None:
                self._say(f"ssh doesn't start: {error.message}")
            elif attempt != self._attempt:
                os.kill(pid, signal.SIGHUP)  # the tab was closed meanwhile
            else:
                self._pid = pid

        # Below what an earlier connection left, if anything. Horda's own text, never the VM's.
        if self._terminal.get_cursor_position()[0] > 0:
            self._terminal.feed(b"\r\n")
        self.mark = shell.new_mark()
        argv = ssh.login(self.vm, address, shell.start(self.folder, self._follow, self.mark))
        self._terminal.spawn_async(
            Vte.PtyFlags.DEFAULT, None, argv, None, GLib.SpawnFlags.SEARCH_PATH,
            None, None, -1, None, started, None,
        )  # fmt: skip

    def _ended(self, status: int) -> None:
        """`status` is as waitpid() gives it, see R_vte."""
        self._pid = None
        if not self.get_realized():
            return  # the tab was closed, and that ended ssh
        code = os.waitstatus_to_exitcode(status)
        if 0 <= code < FAILED:
            view = self.get_ancestor(Adw.TabView)
            if view is not None:
                view.close_page(view.get_page(self))
        else:
            self._say(f"The connection to {self.vm.label} ended.")

    def _say(self, problem: str) -> None:
        self._banner.set_title(problem)
        self._banner.set_revealed(True)

    def _close(self) -> None:
        """The tab or the window was closed. Python may hold the terminal for a long time yet, and
        ssh would go on running."""
        self._attempt += 1
        if self._pid is None:
            return
        pid, self._pid = self._pid, None
        try:
            os.kill(pid, signal.SIGHUP)
        except ProcessLookupError:
            return  # ssh ended a moment ago; VTE tells of it once it has shown what ssh said last


def _monospace_font() -> str | None:
    """The font that GNOME's settings give terminals, if they are there."""
    source = Gio.SettingsSchemaSource.get_default()
    schema = None if source is None else source.lookup("org.gnome.desktop.interface", True)
    if schema is None:
        return None
    font: str = Gio.Settings.new_full(schema, None, None).get_string("monospace-font-name")
    return font
