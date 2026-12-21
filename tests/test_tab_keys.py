"""Horda's own keys, Linux's and a Mac's, as Qt reports a key on each. A Mac's are tried here too:
nothing of theirs needs a Mac, but what Qt reports there, which tests_mac/ can't press."""

import pytest
from PySide6.QtCore import Qt

from horda.tab_keys import ALT, CTRL, LINUX, MAC, META, SHIFT, Do, Press

NONE = Qt.KeyboardModifier.NoModifier
KEY = Qt.Key

LINUX_DIGITS = dict(zip("1234567890", range(10, 20), strict=True))
"""Each digit's scan code, Linux's key code plus 8."""

MAC_DIGITS = dict(zip("1234567890", (18, 19, 20, 21, 23, 22, 26, 28, 25, 29), strict=True))
"""Each digit's virtual key, kVK_ANSI_1 and on."""


def on_linux(key, held, scan_code=0, ctrl_tab=False):
    return LINUX.taken(Press(key, held, scan_code, 0), ctrl_tab)


def on_a_mac(key, held, virtual_key=0xFFFF, ctrl_tab=False):
    """A Mac gives no scan code."""
    return MAC.taken(Press(key, held, 0, virtual_key), ctrl_tab)


@pytest.mark.parametrize("digit", "1234567890")
def test_a_digit_by_its_place_shows_the_tab_of_that_place(digit):
    """On a French keyboard, the 1 types `&`; with Alt, a Mac's Option, it types `¡`."""
    assert on_linux(KEY.Key_Ampersand, ALT, LINUX_DIGITS[digit]) == int(digit)
    assert on_a_mac(KEY.Key_exclamdown, CTRL, MAC_DIGITS[digit]) == int(digit)
    # Code-server's: on Linux Ctrl with a digit, on a Mac the Control key; and Option types.
    assert on_linux(KEY.Key_1, CTRL, LINUX_DIGITS[digit]) is None
    assert on_a_mac(KEY.Key_1, META, MAC_DIGITS[digit]) is None
    assert on_a_mac(KEY.Key_1, ALT, MAC_DIGITS[digit]) is None


def test_alt_and_home_show_projects_on_linux_alone():
    assert on_linux(KEY.Key_Home, ALT) == 0
    assert on_a_mac(KEY.Key_Home, CTRL) is None


def test_the_tab_before_or_after_is_alt_and_an_arrow_on_linux():
    assert on_linux(KEY.Key_Left, ALT) is Do.BEFORE
    assert on_linux(KEY.Key_Right, ALT) is Do.AFTER
    # Code-server's selection, and the page keys, which were Horda's once.
    assert on_linux(KEY.Key_Left, ALT | SHIFT) is None
    assert on_linux(KEY.Key_PageUp, ALT) is None
    assert on_linux(KEY.Key_PageDown, ALT | SHIFT) is None
    assert on_linux(KEY.Key_Tab, CTRL) is None


@pytest.mark.parametrize("typed", [KEY.Key_BraceLeft, KEY.Key_BracketLeft, KEY.Key_Udiaeresis])
def test_the_tab_before_or_after_is_command_shift_and_a_bracket_on_a_mac(typed):
    """By the bracket's place, whatever is typed there: on a German layout, `ü`."""
    assert on_a_mac(typed, CTRL | SHIFT, 0x21) is Do.BEFORE
    assert on_a_mac(typed, CTRL | SHIFT, 0x1E) is Do.AFTER
    # Option with the arrows moves by a word, as everywhere on a Mac.
    assert on_a_mac(KEY.Key_Left, ALT, 0x7B) is None
    assert on_a_mac(KEY.Key_Tab, META, 0x30) is None


def test_with_the_switch_the_control_key_and_tab_change_the_tabs_in_place_of_the_others():
    """Qt reports Shift+Tab as Backtab; on a Mac, the Control key as Meta."""
    assert on_linux(KEY.Key_Tab, CTRL, ctrl_tab=True) is Do.AFTER
    assert on_linux(KEY.Key_Backtab, CTRL | SHIFT, ctrl_tab=True) is Do.BEFORE
    assert on_linux(KEY.Key_Left, ALT, ctrl_tab=True) is None
    assert on_linux(KEY.Key_Tab, ALT, ctrl_tab=True) is None
    assert on_a_mac(KEY.Key_Tab, META, 0x30, ctrl_tab=True) is Do.AFTER
    assert on_a_mac(KEY.Key_Backtab, META | SHIFT, 0x30, ctrl_tab=True) is Do.BEFORE
    assert on_a_mac(KEY.Key_BraceLeft, CTRL | SHIFT, 0x21, ctrl_tab=True) is None
    # ⌘Tab is the Mac's own, between the apps.
    assert on_a_mac(KEY.Key_Tab, CTRL, 0x30, ctrl_tab=True) is None


def test_the_menu_and_closing_a_tab():
    assert on_linux(KEY.Key_T, ALT) is Do.MENU
    assert on_linux(KEY.Key_W, CTRL | ALT) is Do.CLOSE
    assert on_a_mac(KEY.Key_T, CTRL | ALT, 0x11) is Do.MENU
    assert on_a_mac(KEY.Key_W, CTRL | ALT, 0x0D) is Do.CLOSE
    # code-server's Go to Symbol in Workspace, and its Close Editor.
    assert on_a_mac(KEY.Key_T, CTRL, 0x11) is None
    assert on_a_mac(KEY.Key_W, CTRL, 0x0D) is None
    assert on_linux(KEY.Key_W, ALT) is None


def test_the_keys_are_written_as_qt_writes_them():
    """The menu shows them as the system does, ⌘0 on a Mac: see action_menu.written."""
    assert (LINUX.projects, MAC.projects) == ("Alt+0", "Ctrl+0")
    assert (LINUX.ctrl_shift_tab, MAC.ctrl_shift_tab) == ("Ctrl+Shift+Tab", "Meta+Shift+Tab")


def test_the_keypad_is_not_held():
    assert on_linux(KEY.Key_T, ALT | Qt.KeyboardModifier.KeypadModifier) is Do.MENU
    assert on_linux(KEY.Key_T, NONE) is None
