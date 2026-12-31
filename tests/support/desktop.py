"""A real GNOME compositor without a screen, so the tests press real keys in real windows."""

import contextlib
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from jeepney import DBusAddress, HeaderFields, MessageType, message_bus, new_method_call, new_signal
from jeepney.io.blocking import DBusConnection, open_dbus_connection

REMOTE = "org.gnome.Mutter.RemoteDesktop"
_LOGIND = "org.freedesktop.login1"

# A bus that can start nothing: with the usual service folders, GNOME's portals and gvfs would come
# up and leave mounts behind.
_BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>{address}</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""

# Linux key codes, which follow the keys' places on a US keyboard.
_ROWS = {2: "1234567890-=", 16: "qwertyuiop[]", 30: "asdfghjkl;'`", 44: "zxcvbnm,./"}
KEYS = {key: first + i for first, row in _ROWS.items() for i, key in enumerate(row)}
KEYS |= {"Escape": 1, "Backspace": 14, "Tab": 15, "Enter": 28, "Ctrl": 29, "Shift": 42, "Alt": 56}
KEYS |= {"\\": 43, " ": 57, "Home": 102, "Up": 103, "PageUp": 104, "Left": 105, "Right": 106}
KEYS |= {"End": 107, "Down": 108, "PageDown": 109, "Insert": 110, "Delete": 111}
KEYS |= {f"F{number}": 58 + number for number in range(1, 11)}
# What Shift makes of a key on a US keyboard.
_SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./", strict=True))
# BTN_LEFT, BTN_RIGHT and BTN_MIDDLE, from linux/input-event-codes.h.
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}
# NotifyPointerAxis's flags, from mutter's D-Bus interface; NotifyPointerAxisDiscrete's axis.
_LIFTED, _FINGER, _VERTICAL = 1, 4, 0


class Desktop:
    """Starts a D-Bus of its own and mutter on it, and points this process's Qt there."""

    def __init__(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="horda-")
        runtime = Path(self._folder.name)
        address = f"unix:path={runtime}/bus"
        system = f"unix:path={runtime}/system-bus"
        os.environ.update(
            XDG_RUNTIME_DIR=str(runtime),
            XDG_CACHE_HOME=str(runtime / "cache"),
            # Where the window writes its desktop entry, instead of among the user's applications.
            XDG_DATA_HOME=str(runtime / "data"),
            DBUS_SESSION_BUS_ADDRESS=address,
            # logind's, which `wake` plays.
            DBUS_SYSTEM_BUS_ADDRESS=system,
            WAYLAND_DISPLAY="horda-test",
            QT_QPA_PLATFORM="wayland",
            GSETTINGS_BACKEND="memory",
        )
        # By any of these Qt knows the desktop, and on GNOME takes its font, bigger than CI's.
        for desktop in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "GNOME_DESKTOP_SESSION_ID"):
            os.environ.pop(desktop, None)
        os.environ.pop("KDE_FULL_SESSION", None)
        # Chromium refuses its sandbox to root, as whom the tests run in podman and in CI.
        if os.geteuid() == 0:
            os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
        self._log = (runtime / "log").open("wb")
        (runtime / "bus.conf").write_text(_BUS.format(address=address))
        self._bus = self._start("dbus-daemon", "--nofork", f"--config-file={runtime}/bus.conf")
        (runtime / "system-bus.conf").write_text(_BUS.format(address=system))
        # Chromium connects to it, and aborts if it ends first: so it ends with this process.
        self._start_until_we_end(
            "dbus-daemon", "--nofork", f"--config-file={runtime}/system-bus.conf"
        )
        self._wait_for(runtime / "bus")
        self._wait_for(runtime / "system-bus")
        self._mutter = self._start(
            "mutter", "--headless", "--wayland", "--no-x11",
            "--wayland-display=horda-test", "--virtual-monitor=1400x950",
        )  # fmt: skip
        self._wait_for(runtime / "horda-test")
        # Blocking calls: what the compositor does with them, it does in a process of its own.
        self._dbus = open_dbus_connection(address)
        (self._session,) = self._call("/org/gnome/Mutter/RemoteDesktop", REMOTE, "CreateSession")
        self._call(self._session, f"{REMOTE}.Session", "Start")
        # The compositor has no keyboard until the first key, and without one no window is active.
        self.press("Shift")
        # Nor a pointer until the first move: made by a click's moves, it may miss the click.
        self._move(-5000.0, -5000.0)
        self._logind: DBusConnection | None = None

    def stop(self) -> None:
        self._dbus.close()
        if self._logind is not None:
            self._logind.close()
        for process in (self._mutter, self._bus):
            process.terminate()
            process.wait()
        self._log.close()
        self._folder.cleanup()

    def wake(self) -> None:
        """Says what logind says once the client machine woke up from a suspend."""
        if self._logind is None:
            self._logind = open_dbus_connection(os.environ["DBUS_SYSTEM_BUS_ADDRESS"])
            self._logind.send_and_get_reply(message_bus.RequestName(_LOGIND), timeout=5)
        manager = DBusAddress("/org/freedesktop/login1", interface=f"{_LOGIND}.Manager")
        self._logind.send(new_signal(manager, "PrepareForSleep", "b", (False,)))

    def press(self, combination: str, until: Callable[[], object] | None = None) -> None:
        """Presses keys together, as in "Alt+2"; and holds them down `until` that holds, as a hand
        does while a menu opens. mutter refuses a menu the keyboard for a key that is up again, so
        hold it until the menu has the keyboard, not only until it shows."""
        keys = combination.split("+")
        for key in keys:
            self._key(key, True)
        if until is not None:
            wait_until(until)
        for key in reversed(keys):
            self._key(key, False)

    @contextlib.contextmanager
    def holding(self, key: str) -> Iterator[None]:
        """Holds the key down while the block runs, as a hand holds Shift for a Shift+click."""
        self._key(key, True)
        try:
            yield
        finally:
            self._key(key, False)

    def type(self, text: str) -> None:
        for char in text:
            if char.isupper():
                self.press(f"Shift+{char.lower()}")
            elif char in _SHIFTED:
                self.press(f"Shift+{_SHIFTED[char]}")
            else:
                self.press(char)

    def click(self) -> None:
        """Clicks about the middle of the screen, where the page of a tab is."""
        self.point()
        for down in (True, False):
            self.button(down)

    def point(self) -> None:
        """Puts the pointer about the middle of the screen, at (700, 600).

        The compositor only takes moves: so from the corner, in twenty of them. See
        R_headless_keys.
        """
        self._move(-5000.0, -5000.0)
        self.move(700.0, 600.0, 20)

    def away(self) -> None:
        """Puts the pointer into the corner of the screen, out of the window: where it rested since
        an earlier test, a tab would look as one under the pointer does."""
        self.move(-5000.0, -5000.0, 1)

    def move(self, x: float, y: float, steps: int) -> None:
        """Moves the pointer this far in so many steps, and waits for the window to take them in:
        before that, a click or another move may go elsewhere. See R_headless_keys."""
        for _ in range(steps):
            self._move(x / steps, y / steps)
        later = time.monotonic() + 0.3
        wait_until(lambda: time.monotonic() > later)

    def button(self, down: bool, button: str = "left") -> None:
        """Presses a button of `BUTTONS`, or lets it go."""
        self._remote("NotifyPointerButton", "ib", (BUTTONS[button], down))

    def scroll(self, pixels: int) -> None:
        """Scrolls down so far with two fingers on a touchpad, up if negative, 2 px at a time, and
        lifts them. The window gets it in pixels, as from a real one. See R_headless_keys."""
        step = 2.0 if pixels > 0 else -2.0
        for _ in range(abs(pixels) // 2):
            self._remote("NotifyPointerAxis", "ddu", (0.0, step, _FINGER))
        self._remote("NotifyPointerAxis", "ddu", (0.0, 0.0, _FINGER | _LIFTED))

    def wheel(self, clicks: int) -> None:
        """Turns the mouse wheel down so many clicks, up if negative."""
        self._remote("NotifyPointerAxisDiscrete", "ui", (_VERTICAL, clicks))

    def _move(self, x: float, y: float) -> None:
        self._remote("NotifyPointerMotionRelative", "dd", (x, y))

    def _key(self, key: str, down: bool) -> None:
        self._remote("NotifyKeyboardKeycode", "ub", (KEYS[key], down))

    def _remote(self, method: str, signature: str, body: tuple) -> None:
        self._call(self._session, f"{REMOTE}.Session", method, signature, body)

    def _call(
        self, path: str, interface: str, method: str, signature: str | None = None, body=()
    ) -> tuple:
        # The compositor's socket is there a moment before its D-Bus name is.
        deadline = time.monotonic() + 10
        call = new_method_call(DBusAddress(path, REMOTE, interface), method, signature, body)
        while True:
            reply = self._dbus.send_and_get_reply(call, timeout=5)
            if reply.header.message_type != MessageType.error:
                return reply.body
            error = reply.header.fields.get(HeaderFields.error_name)
            if error != "org.freedesktop.DBus.Error.ServiceUnknown" or time.monotonic() > deadline:
                raise AssertionError(f"{method}: {error} {reply.body}")
            time.sleep(0.05)

    def _start(self, *command: str) -> subprocess.Popen[bytes]:
        return subprocess.Popen(command, stdout=self._log, stderr=self._log)

    def _start_until_we_end(self, *command: str) -> None:
        """Starts a program that ends once this process has, however it ends: a shell beside it
        waits for the end of a pipe, whose other end this process holds and never closes. In a
        session of its own, so that a Ctrl+C in the terminal ends it no earlier.

        Not with prctl's PR_SET_PDEATHSIG: natively on Fedora, SELinux gives dbus-daemon a domain
        of its own as it starts, with which the kernel forgets that signal, so a bus stayed behind
        after every run."""
        held, _ = os.pipe()
        subprocess.Popen(
            ["sh", "-c", '"$@" & read -r _; kill $!', "sh", *command],
            stdin=held, stdout=self._log, stderr=self._log, start_new_session=True,
        )  # fmt: skip
        os.close(held)

    def _wait_for(self, path: Path) -> None:
        deadline = time.monotonic() + 10
        while not path.exists():
            if time.monotonic() > deadline:
                log = Path(self._folder.name, "log").read_text(errors="replace")
                raise TimeoutError(f"{path.name} didn't come up:\n{log}")
            time.sleep(0.05)


def wait_until(
    condition: Callable[[], object],
    seconds: float = 20,
    instead: Callable[[], object] | None = None,
) -> None:
    """Runs the main loop until the condition holds; fails if it never does, saying what there
    was `instead`, if given. Long by default, as only a test that fails waits for all of it: on half
    a CPU, a page took 5.6 seconds to come. Qt's loop, a few milliseconds at a time: so Qt also
    deletes what was deleted later. One timer for the whole wait, and not QTimer.singleShot, in
    which PySide crashes once in a great many: see U_pyside_freed_wrapper."""
    # Only here, as the smoke tests, which have no Qt, press keys too.
    from PySide6.QtCore import QEventLoop, QTimer

    loop, timer = QEventLoop(), QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() >= deadline:
            raise AssertionError(
                "waited in vain" if instead is None else f"waited in vain, there was {instead()!r}"
            )
        timer.start(5)
        loop.exec()
