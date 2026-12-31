"""Horda's own keys, as Qt reports a key."""

import pytest
from PySide6.QtCore import Qt

from horda.tab_keys import ALT, CTRL, SHIFT, Do, Press, taken

NONE = Qt.KeyboardModifier.NoModifier
KEY = Qt.Key

DIGITS = dict(zip("1234567890", range(10, 20), strict=True))
"""Each digit's scan code, Linux's key code plus 8."""


def pressed(key, held, scan_code=0, ctrl_tab=False):
    return taken(Press(key, held, scan_code), ctrl_tab)


@pytest.mark.parametrize("digit", "1234567890")
def test_a_digit_by_its_place_shows_the_tab_of_that_place(digit):
    """On a French keyboard, the 1 types `&`."""
    assert pressed(KEY.Key_Ampersand, ALT, DIGITS[digit]) == int(digit)
    assert pressed(KEY.Key_1, CTRL, DIGITS[digit]) is None  # code-server's


def test_alt_and_home_show_projects():
    assert pressed(KEY.Key_Home, ALT) == 0


def test_the_tab_before_or_after_is_alt_and_an_arrow():
    assert pressed(KEY.Key_Left, ALT) is Do.BEFORE
    assert pressed(KEY.Key_Right, ALT) is Do.AFTER
    # Code-server's selection, and the page keys, which were Horda's once.
    assert pressed(KEY.Key_Left, ALT | SHIFT) is None
    assert pressed(KEY.Key_PageUp, ALT) is None
    assert pressed(KEY.Key_PageDown, ALT | SHIFT) is None
    assert pressed(KEY.Key_Tab, CTRL) is None


def test_with_the_switch_ctrl_tab_changes_the_tabs_in_place_of_the_arrows():
    """Qt reports Shift+Tab as Backtab."""
    assert pressed(KEY.Key_Tab, CTRL, ctrl_tab=True) is Do.AFTER
    assert pressed(KEY.Key_Backtab, CTRL | SHIFT, ctrl_tab=True) is Do.BEFORE
    assert pressed(KEY.Key_Left, ALT, ctrl_tab=True) is None
    assert pressed(KEY.Key_Tab, ALT, ctrl_tab=True) is None


def test_the_menu_and_closing_a_tab():
    assert pressed(KEY.Key_T, ALT) is Do.MENU
    assert pressed(KEY.Key_W, CTRL | ALT) is Do.CLOSE
    assert pressed(KEY.Key_W, ALT) is None


def test_collapsing_the_tabs_goes_by_the_letter():
    """Wherever the layout has the Q, as a French one has it at the A's place."""
    assert pressed(KEY.Key_Q, ALT, 38) is Do.COLLAPSE
    assert pressed(KEY.Key_A, ALT, 24) is None
    assert pressed(KEY.Key_Q, ALT | SHIFT) is None
    assert pressed(KEY.Key_Q, CTRL) is None


def test_the_keypad_is_not_held():
    assert pressed(KEY.Key_T, ALT | Qt.KeyboardModifier.KeypadModifier) is Do.MENU
    assert pressed(KEY.Key_T, NONE) is None
