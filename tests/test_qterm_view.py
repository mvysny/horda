"""Terminals that qtermwidget draws, in the whole window: what a terminal tab does, with
qtermwidget's widget in place of Horda's own. See D_qtermwidget and horda.ui.qterm_view."""

from pathlib import Path

from PySide6.QtGui import QGuiApplication

from horda.ui.qterm_view import QTermView
from horda.ui.window import Window
from tests.desktop import Desktop, wait_until
from tests.test_terminal_tab import ring
from tests.window import (
    menu,
    open_folder,
    page,
    prompted,
    ringing,
    shown_terminal,
    tab,
    tab_order,
    terminal,
)


def open_shell(window: Window, desktop: Desktop) -> QTermView:
    """Opens shop, and a terminal from it, which qtermwidget draws; waits for the prompt."""
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shown = shown_terminal(window)
    assert isinstance(shown, QTermView)
    return shown


def enter(desktop: Desktop, command: str) -> None:
    desktop.type(command)
    desktop.press("Enter")


def test_types_prints_copies_and_pastes_and_its_end_closes_the_tab(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window(qtermwidget=True)
    shown = open_shell(window, desktop)
    # Backspace takes a character back, as ^? does: qtermwidget's own keys would send ^H.
    desktop.type("echo hellx")
    desktop.press("Backspace")
    enter(desktop, "o")
    wait_until(lambda: "\nhello\n" in terminal(window))
    shown.select_all()
    desktop.press("Ctrl+Shift+c")
    clipboard = QGuiApplication.clipboard()
    wait_until(lambda: "hello" in clipboard.text())
    clipboard.setText("echo pasted")
    desktop.press("Ctrl+Shift+v")
    wait_until(lambda: terminal(window).rstrip().endswith("echo pasted"))
    desktop.press("Enter")
    wait_until(lambda: "\npasted\n" in terminal(window))
    enter(desktop, "exit")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


def test_the_title_goes_under_the_tab_as_text_and_a_bell_marks_it(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    shown = tab(window, ">_ shop")
    assert shown.subtitle == ""
    enter(desktop, "printf '\\033]2;Fix the <b>cart</b>\\007'")
    wait_until(lambda: shown.subtitle == "Fix the <b>cart</b>")
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    ring(boxes, vm)
    wait_until(lambda: ringing(window) == [">_ shop"])
    desktop.press("Alt+2")
    wait_until(lambda: ringing(window) == [])
    wait_until(lambda: "\n42" in terminal(window))


def started(vm: Path) -> list[str]:
    said = vm / "lazygit"
    return said.read_text().split() if said.exists() else []


def test_lazygit_runs_in_it_and_q_closes_it(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop", lazygit=True)
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+a", until=lambda: menu(window))
    desktop.press("g")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[⎇ shop]"])
    wait_until(lambda: "lazygit in shop" in terminal(window))
    assert isinstance(shown_terminal(window), QTermView)
    assert started(vm)
    desktop.press("q")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
