import ctypes
import time

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from horda import state
from horda.notices import Notices
from horda.ui import preferences
from horda.unique import TOKEN
from tests.python.test_terminal_tab import cut, enter, open_shop, ring, ring_unheard
from tests.python.test_window import preferences_switch, shown_switch
from tests.support.desktop import wait_until
from tests.support.window import (
    has_keys,
    labels,
    new_terminal,
    preferences_closed,
    prompted,
    ringing,
    tab,
    tab_order,
    terminal,
    toasts,
)

APP_ID = "local.HordaTest"
"""The tests' desktop entry, which the notifications name, see tests/python/conftest.py."""

_LIBC = ctypes.CDLL(None)
_LIBC.getenv.restype = ctypes.c_char_p


def c_getenv(name: str) -> bytes | None:
    """The variable as C's environment has it, which Qt changes and os.environ doesn't see."""
    value: bytes | None = _LIBC.getenv(name.encode())
    return value


def test_sends_plain_text_one_for_each_tab_and_takes_them_back(state_path, notification_server):
    problems: list[str] = []
    clicks: list[str] = []
    notices = Notices(state_path, APP_ID, problems.append)
    notices.send("shop", "Fix <b>cart</b> & more", "web on tower · ~/R&D <x>", clicks.append)
    wait_until(lambda: notification_server.shown)
    shown = notification_server.only()
    # The body is markup to GNOME, the title never is: R_gnome_notifications.
    assert (shown.app, shown.title, shown.body) == (
        "Horda",
        "Fix <b>cart</b> & more",
        "web on tower · ~/R&amp;D &lt;x&gt;",
    )
    assert shown.hints == {"desktop-entry": ("s", APP_ID), "urgency": ("y", 1)}
    assert shown.actions[0] == "default"
    # However often a tab rang, one; another tab's comes beside it.
    notices.send("shop", "again", "web", clicks.append)
    notices.send("cart", "Cart", "web", clicks.append)
    wait_until(lambda: len(notification_server.shown) == 2)
    notices.withdraw()
    wait_until(lambda: not notification_server.shown)
    assert (notification_server.sent, sorted(notification_server.closed)) == (2, [1, 2])
    # Taken back before the server answered: closed once it does.
    notices.send("shop", "Shop", "web", clicks.append)
    notices.withdraw()
    wait_until(lambda: notification_server.closed[-1:] == [3])
    assert (notification_server.shown, problems, clicks) == ({}, [], [])
    notices.end()


def test_a_click_calls_back_with_the_token_that_came_before_it(state_path, notification_server):
    clicks: list[str] = []
    notices = Notices(state_path, APP_ID, lambda problem: None)
    notices.send("shop", "Shop", "web", clicks.append)
    wait_until(lambda: notification_server.shown)
    notification_server.click(notification_server.only(), "from-the-notification")
    wait_until(lambda: clicks)
    assert clicks == ["from-the-notification"]
    notices.end()


def test_a_critical_one_is_kept_and_counts_from_the_next(state_path, notification_server):
    notices = Notices(state_path, APP_ID, lambda problem: None)
    notices.set_critical(True)
    assert state.read(state_path).bell_notices_critical
    notices.send("shop", "Shop", "web", lambda token: None)
    wait_until(lambda: notification_server.shown)
    assert notification_server.only().hints["urgency"] == ("y", 2)
    notices.set_on(False)
    assert not Notices(state_path, APP_ID, lambda problem: None).on
    notices.send("cart", "Cart", "web", lambda token: None)
    a_moment()
    assert notification_server.sent == 1
    notices.end()


def test_a_bell_while_another_app_has_the_focus_shows_a_notification_until_horda_has_it(
    hosts, open_window, desktop, code_server, notification_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "printf '\\033]2;Fix <b>cart</b>\\007'")
    wait_until(lambda: tab(window, ">_ shop").text == "Fix <b>cart</b>")
    # While Horda has the focus, the tab tells of it, or the user sees it already.
    ring(hosts, vm)
    wait_until(lambda: "\n42" in terminal(window))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    ring(hosts, vm)
    wait_until(lambda: notification_server.shown)
    shown = notification_server.only()
    assert (shown.title, shown.body) == ("Fix <b>cart</b>", "web on tower · ~/work/shop")
    assert shown.hints == {"desktop-entry": ("s", APP_ID), "urgency": ("y", 1)}
    # However often it rang, one.
    ring(hosts, vm)
    wait_until(lambda: terminal(window).count("\n42") == 3)
    other.close()
    wait_until(lambda: has_keys(window))
    wait_until(lambda: notification_server.closed == [shown.id])
    # The server had a second one before the close: the bus keeps their order.
    assert (notification_server.sent, notification_server.shown) == (1, {})
    assert ringing(window) == []


def test_a_bell_rung_while_the_connection_was_lost_shows_a_notification_once_it_is_back(
    hosts, open_window, desktop, code_server, notification_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    (vm / "refuses-login").touch()
    cut(hosts, vm)
    wait_until(lambda: "Connecting again…" in labels(window))
    ring_unheard(hosts, vm)
    assert (notification_server.sent, ringing(window)) == (0, [])
    (vm / "refuses-login").unlink()
    wait_until(lambda: notification_server.shown, 20)
    assert notification_server.only().body == "web on tower · ~/work/shop"
    assert ringing(window) == [">_ shop"]
    other.close()
    wait_until(lambda: has_keys(window))
    wait_until(lambda: not notification_server.shown and ringing(window) == [])


def test_a_click_on_the_notification_shows_its_tab_and_asks_for_the_focus_with_its_token(
    hosts, open_window, desktop, code_server, notification_server, monkeypatch
):
    monkeypatch.delenv(TOKEN, raising=False)
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    ring(hosts, vm)
    wait_until(lambda: notification_server.shown)
    notification_server.click(notification_server.only(), "from-the-notification")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")
    # The token went to Qt's Wayland, which asked for the focus with it and took it out of the
    # environment, C's: os.environ only copied it as Python started. See R_gnome_notifications.
    wait_until(lambda: c_getenv(TOKEN) is None)
    other.close()
    wait_until(lambda: has_keys(window))
    wait_until(lambda: ringing(window) == [])
    # Gone with the click.
    assert notification_server.closed == []


def test_the_switches_count_from_the_next_bell_and_are_kept(
    hosts, open_window, desktop, code_server, notification_server, state_path
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    switch = preferences_switch(window, desktop, preferences.CRITICAL)
    assert switch.isEnabled() and not switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: state.read(state_path).bell_notices_critical)
    desktop.press("Escape")
    preferences_closed(window)
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    ring(hosts, vm)
    wait_until(lambda: notification_server.shown)
    assert notification_server.only().hints["urgency"] == ("y", 2)
    other.close()
    wait_until(lambda: has_keys(window))
    wait_until(lambda: not notification_server.shown)
    desktop.press("Alt+0")
    wait_until(lambda: tab_order(window)[0] == "[Projects]")
    switch = preferences_switch(window, desktop, preferences.NOTICES)
    assert switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: not state.read(state_path).notify_of_bells)
    critical = shown_switch(window, preferences.CRITICAL)
    assert critical is not None and not critical.parentWidget().isEnabled()
    desktop.press("Escape")
    preferences_closed(window)
    desktop.press("Alt+2")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    ring(hosts, vm)
    wait_until(lambda: terminal(window).count("\n42") == 2)
    a_moment()
    assert notification_server.sent == 1
    other.close()
    wait_until(lambda: has_keys(window))


def test_says_once_why_a_bell_shows_no_notification(hosts, open_window, desktop, code_server):
    """The tests' bus has no notification server, nor starts one."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    said = "Horda can't show a desktop notification of a bell: "
    for times in (1, 2):
        ring(hosts, vm)
        wait_until(lambda times=times: terminal(window).count("\n42") == times)
    a_moment()
    other.close()
    wait_until(lambda: has_keys(window))
    assert len([toast for toast in toasts(window) if toast.startswith(said)]) == 1


def a_moment() -> None:
    """Long enough for a notification that was sent to have reached the server."""
    later = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > later)
