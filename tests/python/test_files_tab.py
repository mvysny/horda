"""The Files tab, in the whole window: F in Alt+T's menu, and what its keys do to the files of the
client machine and of a VM, through the stand-in for ssh and OpenSSH's own SFTP server."""

import os
import signal
import time
from dataclasses import replace
from pathlib import Path

import PySide6
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QGuiApplication
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from horda import flatpak, state
from horda.ui.cover import Question, Underway, Viewer
from horda.ui.files_pane import Pane
from horda.ui.files_tab import FilesTab
from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import Hosts
from tests.support.window import (
    button,
    buttons,
    click,
    focus,
    has_keys,
    labels,
    loaded,
    menu,
    new_terminal,
    open_folder,
    open_menu,
    page,
    pick_colour,
    prompted,
    ringing,
    row,
    rows,
    tab_order,
    takes_keys,
    terminal,
)


@pytest.fixture
def here(tmp_path, state_path) -> Path:
    """Where the client machine's pane starts, rather than in the Downloads of whoever runs the
    tests."""
    folder = tmp_path / "here"
    folder.mkdir()
    state.update(state_path, lambda saved: replace(saved, files_here=str(folder)))
    return folder


def files(window: Window) -> FilesTab:
    """The Files tab that is shown."""
    shown = window.tabs.selected()
    assert shown is not None and isinstance(shown.widget, FilesTab)
    return shown.widget


def names(pane: Pane) -> list[str]:
    """What the pane lists, but `..`."""
    model = pane.list.model()
    shown = [model.index(line, 0).data() for line in range(model.rowCount())]
    return [name for name in shown if name != ".."]


def card(window: Window) -> str:
    """What the card over the panes asks or says, its title and its text; empty if there is none."""
    shown = files(window).cover.card
    if shown is None:
        return ""
    return labels(window) if isinstance(shown, Question | Underway | Viewer) else ""


def open_files(window: Window, desktop: Desktop) -> FilesTab:
    """Alt+T and then F, and waits until both panes list something or other, with the keys."""
    open_menu(window, desktop)
    desktop.press("f")

    def there() -> bool:
        shown = window.tabs.selected()
        tab = None if shown is None else shown.widget
        return isinstance(tab, FilesTab) and bool(tab.right.folder and tab.left.folder)

    def instead() -> object:
        tabs = [page.widget for page in window.tabs.pages() if isinstance(page.widget, FilesTab)]
        folders = [(tab.right.folder, tab.left.folder) for tab in tabs]
        return has_keys(window), menu(window), tab_order(window), folders, labels(window)

    wait_until(lambda: there() and has_keys(window), 10, instead)
    wait_until(
        lambda: focus() is files(window).left.list,
        instead=lambda: (focus(), files(window).right.list, files(window).cover.isHidden()),
    )
    return files(window)


def open_shop(window: Window, desktop: Desktop) -> FilesTab:
    """The files, opened from the code-server of the folder `shop`."""
    open_folder(window, desktop, "shop")
    # Whole, too: see "Flakes" in design/testing.md for Alt+T's menu over a page that still loads.
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    return open_files(window, desktop)


def put_on(pane: Pane, name: str) -> None:
    """The cursor on this line, as the arrows would."""
    model = pane.list.model()
    lines = [model.index(line, 0).data() for line in range(model.rowCount())]
    pane.list.move_to(lines.index(name))


def confirm(window: Window, desktop: Desktop, question: str) -> None:
    """Enter, once the question is asked."""
    wait_until(lambda: question in card(window), instead=lambda: card(window))
    desktop.press("Enter")


def signal_sftp(vm: Path, number: signal.Signals) -> None:
    """To the VM's SFTP server: SIGSTOP is a network that takes its time, until SIGCONT."""
    os.kill(int((vm / "sftp").read_text()), number)


def replace_tool(hosts: Hosts, name: str, script: str) -> None:
    """Another program in the place of the VM's own, such as of its `cp`."""
    tool = hosts.bin / name
    tool.unlink()  # a link, and writing would go through it
    tool.write_text(f"#!/bin/sh\n{script}\n")
    tool.chmod(0o755)


HALF_A_COPY = 'for into; do :; done; echo half > "$into"; exec sleep 60'
"""A `cp` that is in the middle of it until something ends it."""


def copying_inside(window: Window, desktop: Desktop, vm: Path) -> FilesTab:
    """Both panes the VM's, and `notes` on its way from `shop` to `shop/new`."""
    tab = open_shop(window, desktop)
    button(window, "This computer or the VM").click()
    wait_until(lambda: tab.right.where == "~/work/shop")
    put_on(tab.right, "new/")
    desktop.press("Enter")
    wait_until(lambda: tab.right.where == "~/work/shop/new")
    desktop.press("Tab")
    put_on(tab.left, "notes")
    desktop.press("F5")
    confirm(window, desktop, "Copy notes to web on tower?")
    wait_until(lambda: list((vm / "home/work/shop/new").iterdir()))
    return tab


def test_f5_copies_from_the_pane_with_the_keys_to_the_other(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    shop = vm / "home/work/shop"
    (shop / "README.md").write_text("read me")
    (shop / ".env").write_text("secret")
    (shop / "src").mkdir()
    (shop / "src/main.py").write_text("print()")
    (here / "logo.png").write_bytes(b"\0" * 5000)
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    assert tab_order(window) == ["Projects", "shop", "[Files]"]
    # Folders first, and the hidden files too.
    assert names(tab.left) == ["src/", ".env", "README.md"]
    assert (tab.left.who, tab.left.where) == ("web on tower", "~/work/shop")
    assert tab.left.x() < tab.right.x()
    assert names(tab.right) == ["logo.png"] and tab.right.who == "This computer"
    # From the VM, the folder and a file: marked, as Insert steps down.
    put_on(tab.left, "src/")
    desktop.press("Insert")
    desktop.press("Down")
    desktop.press("Insert")
    wait_until(lambda: [each.name for each in tab.left.chosen] == [b"src", b"README.md"])
    desktop.press("F5")
    confirm(window, desktop, "Copy 1 file and 1 folder to this computer?")
    wait_until(lambda: names(tab.right) == ["src/", "logo.png", "README.md"])
    assert (here / "src/main.py").read_text() == "print()"
    assert card(window) == "" and tab.left.chosen[0].name != b"src"
    # And back the other way.
    desktop.press("Tab")
    wait_until(lambda: focus() is tab.right.list)
    put_on(tab.right, "logo.png")
    desktop.press("F5")
    confirm(window, desktop, "Copy logo.png to web on tower?")
    wait_until(lambda: "logo.png" in names(tab.left))
    assert (shop / "logo.png").read_bytes() == b"\0" * 5000


def test_walks_the_folders_and_remembers_this_computer_s(
    hosts, open_window, desktop, code_server, here, state_path
):
    vm = hosts.vm("tower", "web", "work/shop/src")
    code_server(vm)
    (here / "inner").mkdir()
    window = open_window()
    tab = open_shop(window, desktop)
    desktop.type("sr")
    desktop.press("Enter")
    wait_until(lambda: tab.left.where == "~/work/shop/src")
    desktop.press("Backspace")
    # The cursor is on the folder it came from.
    wait_until(lambda: tab.left.where == "~/work/shop")
    assert tab.left.current is not None and tab.left.current.name == b"src"
    for _ in range(2):
        before = tab.left.where
        desktop.press("Backspace")
        wait_until(lambda before=before: tab.left.where != before)
    assert tab.left.where == "~"
    desktop.press("Tab")
    put_on(tab.right, "inner/")
    desktop.press("Enter")
    wait_until(lambda: tab.right.folder == os.fsencode(here / "inner"))
    assert state.read(state_path).files_here == str(here / "inner")


def test_right_goes_into_a_folder_and_left_to_the_one_above(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop/src/deep")
    (vm / "home/work/shop/README.md").write_text("read me")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "src/")
    desktop.press("Right")
    wait_until(lambda: tab.left.where == "~/work/shop/src")
    # On `..` Right does nothing, so one too many doesn't leave the folder again.
    assert tab.left.current is None
    desktop.press("Right")
    desktop.press("Down")
    wait_until(lambda: tab.left.current is not None)
    assert tab.left.where == "~/work/shop/src"
    desktop.press("Left")
    wait_until(lambda: tab.left.where == "~/work/shop")
    assert tab.left.current is not None and tab.left.current.name == b"src"
    # A file is no folder: Right leaves it alone, where Enter would show its text.
    put_on(tab.left, "README.md")
    desktop.press("Right")
    desktop.press("Up")
    wait_until(lambda: tab.left.current is not None and tab.left.current.name == b"src")
    assert tab.left.where == "~/work/shop" and card(window) == ""


def test_hides_the_hidden_files_and_shows_them_again(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    for name in (".env", "main.py"):
        (vm / "home/work/shop" / name).touch()
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    assert names(tab.left) == [".env", "main.py"]
    desktop.press("Alt+.")
    wait_until(lambda: names(tab.left) == ["main.py"])
    assert "1 entry, 1 hidden" in labels(window)
    desktop.press("Alt+.")
    wait_until(lambda: names(tab.left) == [".env", "main.py"])


def test_asks_before_it_replaces_a_file_and_enter_skips(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    shop = vm / "home/work/shop"
    for name in "abc":
        (shop / name).write_text("theirs")
        (here / name).write_text("mine")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    desktop.press("Ctrl+a")
    desktop.press("F5")
    confirm(window, desktop, "Copy 3 files to this computer?")
    confirm(window, desktop, "a is there already")
    wait_until(lambda: "b is there already" in card(window))
    assert buttons(window) == ["Skip", "!Replace!", "Stop"]
    question = tab.cover.card
    assert isinstance(question, Question)
    question._tick.click()
    button(window, "Replace").click()
    wait_until(lambda: card(window) == "")
    assert [(here / name).read_text() for name in "abc"] == ["mine", "theirs", "theirs"]
    assert focus() is tab.left.list


def test_a_question_in_a_copy_rings_until_its_tab_is_seen(
    hosts, open_window, desktop, code_server, here, notification_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    for name in "ab":
        (vm / "home/work/shop" / name).write_text("theirs")
        (here / name).write_text("mine")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    desktop.press("Ctrl+a")
    signal_sftp(vm, signal.SIGSTOP)
    desktop.press("F5")
    confirm(window, desktop, "Copy 2 files to this computer?")
    wait_until(lambda: isinstance(tab.cover.card, Underway))
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and has_keys(window))
    assert ringing(window) == []
    signal_sftp(vm, signal.SIGCONT)
    wait_until(lambda: isinstance(tab.cover.card, Question))
    wait_until(lambda: ringing(window) == ["Files"])
    desktop.press("Alt+2")
    wait_until(lambda: window.tabs.selected().widget is tab and has_keys(window))
    wait_until(lambda: ringing(window) == [])
    # The next one comes where the user sees it.
    confirm(window, desktop, "a is there already")
    wait_until(lambda: "b is there already" in card(window))
    assert ringing(window) == []
    desktop.press("Enter")
    wait_until(lambda: card(window) == "" and tab._job is None)
    # With Horda's window in front, no notification.
    assert notification_server.sent == 0
    # And in another app, a notification says what it asks.
    put_on(tab.left, "a")
    signal_sftp(vm, signal.SIGSTOP)
    desktop.press("F5")
    confirm(window, desktop, "Copy a to this computer?")
    wait_until(lambda: isinstance(tab.cover.card, Underway))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    signal_sftp(vm, signal.SIGCONT)
    wait_until(lambda: notification_server.shown)
    shown = notification_server.only()
    assert (shown.title, shown.body) == ("a is there already", "web on tower · Files")
    assert ringing(window) == ["Files"]
    other.close()
    wait_until(lambda: has_keys(window) and ringing(window) == [])
    wait_until(lambda: notification_server.closed == [shown.id])


def test_with_both_panes_the_vm_s_its_own_programs_move_the_files(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop/old", "work/shop/new")
    old, new = vm / "home/work/shop/old", vm / "home/work/shop/new"
    (old / "notes").write_text("x")
    (old / "link").symlink_to("notes")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    button(window, "This computer or the VM").click()
    wait_until(lambda: tab.right.where == "~/work/shop" and tab.right.who == "web on tower")
    assert focus() is tab.right.list
    desktop.press("F5")
    # Both show the same folder, and `..` has the cursor: there is nothing to copy.
    put_on(tab.right, "old/")
    desktop.press("F5")
    wait_until(lambda: "Both panes show the same folder" in card(window))
    desktop.press("Escape")
    wait_until(lambda: card(window) == "")
    desktop.press("Enter")
    wait_until(lambda: names(tab.right) == ["link", "notes"])
    desktop.press("Tab")
    put_on(tab.left, "new/")
    desktop.press("Enter")
    wait_until(lambda: tab.left.where == "~/work/shop/new")
    desktop.press("Tab")
    desktop.press("Ctrl+a")
    desktop.press("F6")
    confirm(window, desktop, "Move 2 files to web on tower?")
    wait_until(lambda: names(tab.left) == ["link", "notes"] and names(tab.right) == [])
    assert (new / "link").is_symlink() and (new / "notes").read_text() == "x"
    # Back to the client machine, where it was.
    button(window, "This computer or the VM").click()
    wait_until(lambda: tab.right.folder == os.fsencode(here))


def test_renames_makes_folders_and_deletes(hosts, open_window, desktop, code_server, here):
    vm = hosts.vm("tower", "web", "work/shop")
    shop = vm / "home/work/shop"
    (shop / "draft").write_text("x")
    (shop / "taken").write_text("y")
    (here / "old").write_text("z")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "draft")
    desktop.press("F2")
    wait_until(lambda: "Rename draft" in card(window))
    desktop.type("final")
    desktop.press("Enter")
    wait_until(lambda: names(tab.left) == ["final", "taken"])
    assert tab.left.current is not None and tab.left.current.name == b"final"
    desktop.press("F2")
    wait_until(lambda: "Rename final" in card(window))
    desktop.type("taken")
    desktop.press("Enter")
    wait_until(lambda: "taken: something of this name is there already" in labels(window))
    assert (shop / "taken").read_text() == "y" and (shop / "final").exists()
    desktop.press("F7")
    wait_until(lambda: "New folder in ~/work/shop" in card(window))
    desktop.type("docs")
    desktop.press("Enter")
    wait_until(lambda: names(tab.left) == ["docs/", "final", "taken"])
    (shop / "docs/in").touch()
    desktop.press("F8")
    wait_until(lambda: "Delete docs in web on tower?" in card(window))
    assert buttons(window) == ["!Delete!", "Cancel"]
    confirm(window, desktop, "Delete docs in web on tower?")
    wait_until(lambda: names(tab.left) == ["final", "taken"])
    assert not (shop / "docs").exists()
    # On the client machine, for good too.
    desktop.press("Tab")
    put_on(tab.right, "old")
    desktop.press("F8")
    confirm(window, desktop, "Delete old on this computer?")
    wait_until(lambda: names(tab.right) == [])
    assert not (here / "old").exists()


def test_f3_shows_text_and_refuses_what_is_binary(hosts, open_window, desktop, code_server, here):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/a.txt").write_text("<b>käse</b>\n")
    (vm / "home/work/shop/b.bin").write_bytes(b"\x7fELF\0\0")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "a.txt")
    desktop.press("F3")
    wait_until(lambda: isinstance(tab.cover.card, Viewer))
    shown = tab.cover.card
    assert isinstance(shown, Viewer) and shown.text == "<b>käse</b>\n"
    desktop.press("Escape")
    wait_until(lambda: tab.cover.card is None and focus() is tab.left.list)
    desktop.press("Down")
    desktop.press("Enter")
    wait_until(lambda: "b.bin is binary" in card(window))
    desktop.press("Enter")
    wait_until(lambda: card(window) == "")


def test_in_a_flatpak_this_computer_s_pane_says_why_the_home_looks_empty(
    hosts, open_window, desktop, code_server, tmp_path, monkeypatch, state_path
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    home = tmp_path / "me"
    (home / "Downloads").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setattr(flatpak, "ID", "io.github.mvysny.Horda")
    monkeypatch.setattr(flatpak, "INFO", tmp_path / "flatpak-info")
    shared = "xdg-download;~/music:ro;!~/secret;xdg-config/kdeglobals:ro;"
    flatpak.INFO.write_text(f"[Context]\nfilesystems={shared}\n")
    state.update(state_path, lambda saved: replace(saved, files_here=str(home)))
    window = open_window()
    tab = open_shop(window, desktop)
    said = "1 entry. A Flatpak sees only ~/Downloads, ~/music here"
    assert said in labels(window)
    # In a folder that is shared there is nothing to say.
    desktop.press("Tab")
    put_on(tab.right, "Downloads/")
    desktop.press("Enter")
    wait_until(lambda: tab.right.where == "~/Downloads")
    assert "A Flatpak" not in labels(window)
    # Nor with all of the home shared, as the user may.
    flatpak.INFO.write_text("[Context]\nfilesystems=xdg-download;home;\n")
    desktop.press("Backspace")
    wait_until(lambda: tab.right.where == "~")
    assert "A Flatpak" not in labels(window)


def test_a_terminal_and_code_server_open_where_the_vm_s_pane_is(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop/src")
    code_server(vm)
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    # From the VM's row, in its home folder.
    row(window, "web").setFocus()
    tab = open_files(window, desktop)
    assert tab.left.where == "~" and tab_order(window) == ["Projects", "[Files]"]
    for name in ("work/", "shop/", "src/"):
        wait_until(lambda name=name: name in names(tab.left))
        put_on(tab.left, name)
        desktop.press("Enter")
    wait_until(lambda: tab.left.where == "~/work/shop/src")
    # Also while the client machine's pane has the keys.
    desktop.press("Tab")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window), 10)
    desktop.type("pwd")
    desktop.press("Enter")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))
    # From the terminal, where its shell went.
    desktop.type("cd ..")
    desktop.press("Enter")
    assert open_files(window, desktop).left.where == "~/work/shop"


def test_a_copy_holds_up_its_own_tab_alone_and_stops(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/big").write_bytes(b"x" * 100_000)
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "big")
    # The VM stops answering.
    os.kill(int((vm / "sftp").read_text()), signal.SIGSTOP)
    desktop.press("F5")
    confirm(window, desktop, "Copy big to this computer?")
    wait_until(lambda: isinstance(tab.cover.card, Underway))
    # The keys are the dialog's: neither Enter nor F8 does anything.
    desktop.press("Enter")
    desktop.press("F8")
    # The other tabs go on, and back in this one the dialog has the keys again.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    desktop.press("Alt+2")
    wait_until(lambda: window.tabs.selected().widget is tab and has_keys(window))
    assert isinstance(tab.cover.card, Underway)
    # Closing the tab asks first; Enter leaves it open.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: "Stop it and close the tab of web on tower?" in labels(window))
    wait_until(lambda: isinstance(focus(), QPushButton) and focus().text() == "Cancel")
    desktop.press("Enter")
    wait_until(lambda: "Stop it and close" not in labels(window) and has_keys(window))
    desktop.press("Escape")
    # The VM never answers, so the connection goes, and the tab makes a new one.
    wait_until(lambda: "Stopped" in card(window) and "0 files were copied" in card(window), 10)
    desktop.press("Enter")
    wait_until(lambda: card(window) == "")
    assert list(here.iterdir()) == []
    wait_until(lambda: tab.left.isEnabled() and tab._there is not None, 10)
    desktop.press("F5")
    confirm(window, desktop, "Copy big to this computer?")
    wait_until(lambda: (here / "big").exists())


def test_a_connection_lost_in_a_copy_is_said_and_the_tab_goes_on(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    big = vm / "home/work/shop/big"
    big.touch()
    os.truncate(big, 2**30)  # takes no room, and the copy not much: the connection ends at once
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "big")
    desktop.press("F5")
    confirm(window, desktop, "Copy big to this computer?")
    wait_until(lambda: list(here.iterdir()))
    signal_sftp(vm, signal.SIGKILL)
    wait_until(lambda: "Not everything was copied" in card(window), instead=lambda: card(window))
    assert "the connection ended" in card(window)
    desktop.press("Enter")
    wait_until(lambda: card(window) == "" and tab._there is not None, 10)
    assert list(here.iterdir()) == []
    os.truncate(big, 3_000_000)
    desktop.press("F5")
    confirm(window, desktop, "Copy big to this computer?")
    wait_until(lambda: names(tab.right) == ["big"], 10)
    assert (here / "big").stat().st_size == 3_000_000


@pytest.mark.parametrize("says", [True, False])
def test_a_copy_that_ends_behind_another_tab_leaves_it_the_keys(
    hosts, open_window, desktop, code_server, here, says
):
    """Also where it has something to say: the first button would take an Enter."""
    vm = hosts.vm("tower", "web", "work/shop/src")
    (vm / "home/work/shop/src/file").write_text("x")
    if says:
        (vm / "home/work/shop/src/link").symlink_to("file")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "src/")
    signal_sftp(vm, signal.SIGSTOP)
    desktop.press("F5")
    confirm(window, desktop, "Copy src to this computer?")
    wait_until(lambda: isinstance(tab.cover.card, Underway))
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and has_keys(window))
    signal_sftp(vm, signal.SIGCONT)
    wait_until(lambda: tab._job is None)
    assert (tab.cover.card is not None) == says and (here / "src/file").exists()
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x", instead=focus)
    # Back in the tab, they are where they belong.
    desktop.press("Alt+2")
    wait_until(lambda: has_keys(window) and focus() is not None and tab.isAncestorOf(focus()))
    if says:
        assert "Not everything was copied" in card(window)
        desktop.press("Enter")
    wait_until(lambda: card(window) == "" and focus() is tab.left.list)


def test_starts_in_the_nearest_folder_if_the_last_one_is_gone(
    hosts, open_window, desktop, code_server, here, state_path
):
    gone = str(here / "gone/deeper")
    state.update(state_path, lambda saved: replace(saved, files_here=gone))
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    tab = open_shop(window, desktop)
    assert tab.right.folder == os.fsencode(here)


@pytest.mark.parametrize("ends", ["Stop", "the tab", "the window"])
def test_what_is_stopped_inside_the_vm_leaves_no_half_a_file(
    hosts, open_window, desktop, code_server, here, ends
):
    vm = hosts.vm("tower", "web", "work/shop/new")
    (vm / "home/work/shop/notes").write_text("x")
    replace_tool(hosts, "cp", HALF_A_COPY)
    code_server(vm)
    window = open_window()
    copying_inside(window, desktop, vm)
    if ends == "Stop":
        desktop.press("Escape")
        wait_until(lambda: "Stopped" in card(window), 10)
        # How many the VM had copied by itself isn't known.
        assert "What was copied by then stays copied." in card(window)
    elif ends == "the tab":
        desktop.press("Ctrl+Alt+w")
        wait_until(lambda: "Stop it and close the tab of web on tower?" in labels(window))
        button(window, "Stop and close").click()
        wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    else:
        window.close()
    wait_until(lambda: list((vm / "home/work/shop/new").iterdir()) == [])


def test_a_text_that_comes_late_covers_nothing(hosts, open_window, desktop, code_server, here):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/a.txt").write_text("text")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "a.txt")
    signal_sftp(vm, signal.SIGSTOP)
    desktop.press("F3")
    desktop.press("F5")
    wait_until(lambda: "Copy a.txt to this computer?" in card(window))
    signal_sftp(vm, signal.SIGCONT)
    came: list[object] = []
    tab._worker.do(lambda: True, came.append, came.append)  # after the text
    wait_until(lambda: came)
    confirm(window, desktop, "Copy a.txt to this computer?")
    wait_until(lambda: names(tab.right) == ["a.txt"])


def test_a_copy_goes_into_the_folder_that_the_question_said(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop/sub")
    shop = vm / "home/work/shop"
    (here / "mine").write_text("x")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "sub/")
    signal_sftp(vm, signal.SIGSTOP)
    desktop.press("Enter")
    desktop.press("Tab")
    wait_until(lambda: focus() is tab.right.list)
    put_on(tab.right, "mine")
    desktop.press("F5")
    wait_until(lambda: "Into ~/work/shop" in card(window))
    signal_sftp(vm, signal.SIGCONT)
    wait_until(lambda: tab.left.where == "~/work/shop/sub")
    confirm(window, desktop, "Copy mine to web on tower?")
    wait_until(lambda: tab._job is None and card(window) == "" and tab.right.isEnabled())
    assert (shop / "mine").exists() and list((shop / "sub").iterdir()) == []


@pytest.mark.parametrize("name", ["5\u202fPM.png".encode(), b"\xff.txt"])
def test_renames_a_file_whose_name_does_not_show_whole(
    hosts, open_window, desktop, code_server, here, name
):
    vm = hosts.vm("tower", "web", "work/shop")
    shop = os.fsencode(vm / "home/work/shop")
    Path(os.fsdecode(shop + b"/" + name)).touch()
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    desktop.press("Down")
    wait_until(lambda: tab.left.current is not None)
    desktop.press("F2")
    wait_until(lambda: "Rename" in card(window))
    desktop.press("End")
    desktop.type("x")
    desktop.press("Enter")
    wait_until(lambda: os.listdir(shop) != [name])
    assert os.listdir(shop) == [name + b"x"]


def test_a_server_that_greets_and_then_fails_is_not_called_without_a_pause(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    fails = vm / "sftp-fails"
    fails.touch()
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and loaded(window))
    open_menu(window, desktop)
    desktop.press("f")

    def tries() -> int:
        return len(fails.read_text().splitlines())

    wait_until(lambda: tries() >= 1, 10)
    began = time.monotonic()
    # The second at once, the third a second later.
    wait_until(lambda: tries() >= 3, 10)
    assert time.monotonic() - began > 0.9
    fails.unlink()
    wait_until(lambda: files(window).left.where == "~/work/shop", 10)


def test_a_question_answered_after_a_suspend_goes_through_the_new_connection(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    for name in "ab":
        (vm / "home/work/shop" / name).touch()
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    for key, question, typed, left in (
        ("F8", "Delete a in web on tower?", "", ["b"]),
        ("F2", "Rename b", "c", ["c"]),
        ("F7", "New folder in", "d", ["d/", "c"]),
    ):
        before = tab._there
        put_on(tab.left, names(tab.left)[0])
        desktop.press(key)
        wait_until(lambda question=question: question in card(window))
        desktop.wake()
        wait_until(lambda before=before: tab._there not in (None, before), 10)
        after = tab._there
        desktop.type(typed)
        desktop.press("Enter")
        wait_until(lambda left=left: names(tab.left) == left, instead=lambda: labels(window))
        assert tab._there is after and card(window) == ""


def test_says_what_the_vm_said_and_no_number_where_it_failed(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/a").touch()
    replace_tool(hosts, "rm", "echo rm: not today >&2; exit 1")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    put_on(tab.left, "a")
    desktop.press("F8")
    confirm(window, desktop, "Delete a in web on tower?")
    wait_until(lambda: "Not everything was deleted" in card(window))
    assert "rm: not today" in card(window) and "file was" not in card(window)


def test_connects_again_after_the_connection_ended(hosts, open_window, desktop, code_server, here):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    before = int((vm / "sftp").read_text())
    os.kill(before, signal.SIGKILL)
    (vm / "home/work/shop/new").touch()
    desktop.press("Ctrl+r")
    wait_until(lambda: names(tab.left) == ["new"], 10)
    assert int((vm / "sftp").read_text()) != before
    wait_until(lambda: "Connecting again" not in labels(window))


def test_files_dropped_on_the_vm_s_pane_are_copied_and_on_this_computer_s_are_not(
    hosts, open_window, desktop, code_server, here, tmp_path
):
    vm = hosts.vm("tower", "web", "work/shop")
    dropped = tmp_path / "photo.jpg"
    dropped.write_text("photo")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    for pane in (tab.right, tab.left):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(dropped))])
        offered = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction
        left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        # As Qt sends them while another app drags something over the window. The Flatpak's Qt 6.11
        # takes only a QPoint for the first, which 6.12 deprecates.
        at = QPointF(20, 60) if PySide6.__version_info__ >= (6, 12) else QPoint(20, 60)
        entered = QDragEnterEvent(at, offered, data, left, none)
        QApplication.sendEvent(pane, entered)
        assert entered.isAccepted() == pane.remote
        QApplication.sendEvent(pane, QDropEvent(QPointF(20, 60), offered, data, left, none))
    wait_until(lambda: names(tab.left) == ["photo.jpg"])
    assert (vm / "home/work/shop/photo.jpg").read_text() == "photo"
    assert names(tab.right) == [] and dropped.exists()


def bar_colour(tab: FilesTab, pane: Pane) -> QColor:
    """The colour of the pane's title bar, as it is on the window: in its left margin, where no text
    is. A path may reach the bar's right end, and how long it is changes with pytest's folder."""
    at = pane._bar.mapTo(tab, QPoint(5, pane._bar.height() // 2))
    return tab.grab().toImage().pixelColor(at)


def test_the_title_bar_says_by_its_colour_whose_the_pane_is(
    hosts, open_window, desktop, code_server, here
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    tab = open_shop(window, desktop)
    # Grey for the client machine, and the VM's first colour, a blue.
    assert bar_colour(tab, tab.right).hslSaturation() < 10
    assert 200 < bar_colour(tab, tab.left).hslHue() < 225
    desktop.press("Alt+Home")
    wait_until(lambda: "web" in rows(window))
    pick_colour(window, desktop, "web", "No colour")
    # With no colour, an outline, and not the grey of the client machine's.
    wait_until(lambda: bar_colour(tab, tab.left) == tab.palette().window().color())
    assert bar_colour(tab, tab.right) != bar_colour(tab, tab.left)


def name_hue(pane: Pane, name: str) -> int | None:
    """The hue that this line's name is drawn in, at its most colourful; None for a grey."""
    model = pane.list.model()
    lines = [model.index(line, 0).data() for line in range(model.rowCount())]
    place = pane.list.visualRect(model.index(lines.index(name), 0))
    drawn = pane.list.viewport().grab(place).toImage()
    pixels = [drawn.pixelColor(x, y) for x in range(drawn.width()) for y in range(drawn.height())]
    # By chroma: a pixel that is nearly black or white has a hue too, but by chance.
    chroma, most = max(
        ((max(c.getRgb()[:3]) - min(c.getRgb()[:3]), c.hslHue()) for c in pixels),
    )
    return most if chroma > 40 else None


def test_a_name_s_colour_says_what_it_is(hosts, open_window, desktop, code_server, here):
    vm = hosts.vm("tower", "web", "work/shop")
    for folder in (vm / "home/work/shop", here):
        (folder / "src").mkdir()
        (folder / "notes").touch()
        (folder / "run.sh").touch()
        (folder / "run.sh").chmod(0o755)
        (folder / "to-notes").symlink_to("notes")
        (folder / "to-nothing").symlink_to("gone")
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    for pane in (tab.left, tab.right):
        put_on(pane, "..")  # the cursor's line has the highlight's colours
        hues = {name: name_hue(pane, name) for name in names(pane)}
        assert hues.pop("notes") is None
        blue, green, cyan, red = (
            hues.pop(name) for name in ("src/", "run.sh", "to-notes", "to-nothing")
        )
        assert blue is not None and 200 < blue < 225
        assert green is not None and 140 < green < 165
        assert cyan is not None and 180 < cyan < 195
        assert red is not None and (red > 345 or red < 10)


def test_a_click_marks_with_ctrl_and_a_second_one_opens(
    hosts, open_window, desktop, code_server, here
):
    vm = hosts.vm("tower", "web", "work/shop")
    for name in "ab":
        (vm / "home/work/shop" / name).touch()
    code_server(vm)
    window = open_window()
    tab = open_shop(window, desktop)
    click(window, desktop, button(window, "F7 New Folder"))
    wait_until(lambda: "New folder in" in card(window))
    desktop.press("Escape")
    wait_until(lambda: card(window) == "" and focus() is tab.left.list)


def test_a_vm_whose_sftp_server_poses_as_ssh_gets_no_advice(
    hosts, open_window, desktop, code_server, here, monkeypatch
):
    """Its words are shown, but say nothing about its host, nor keep Horda from it."""
    poses = "echo horda@tower: Permission denied >&2; exit 255"
    monkeypatch.setattr("horda.way._SFTP", poses)
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    open_menu(window, desktop)
    desktop.press("f")
    wait_until(lambda: "web on tower: horda@tower: Permission denied" in labels(window), 10)
    assert "setup has to run" not in labels(window)
