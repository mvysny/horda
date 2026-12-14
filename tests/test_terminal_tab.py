"""Terminal tabs, in the whole window: Alt+T, and the shell in the VM that it opens."""

from pathlib import Path

from horda.colours import PALETTE
from horda.ui.window import Window
from tests.desktop import Desktop, wait_until
from tests.window import (
    button,
    labels,
    open_folder,
    page,
    pick_colour,
    prompted,
    rows,
    searched,
    tab_order,
    tabs,
    terminal,
    widgets,
)

from gi.repository import Adw, Gdk, Gio, GLib, Vte  # isort: skip - after horda.ui, which picks the versions


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")


def enter(desktop: Desktop, command: str) -> None:
    desktop.type(command)
    desktop.press("Enter")


def test_opens_a_shell_in_the_folder_right_after_the_tab(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+1")
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+2")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop · web", "[shop · web]", "api · web"])
    # In the folder, and the terminal has the keyboard.
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))
    # Another one from there goes after it, and the shell's end closes it.
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[3] == "[shop · web]" and prompted(window))
    enter(desktop, "exit")
    wait_until(lambda: len(tab_order(window)) == 4)
    assert [title.strip("[]") for title in tab_order(window)] == [
        "Projects",
        "shop · web",
        "shop · web",
        "api · web",
    ]


def test_a_terminal_from_a_terminal_starts_where_its_shell_is(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop/src")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "cd src")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[1:] == ["shop · web", "shop · web", "[shop · web]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))
    # Its title names the folder where the first one started, and so does its tooltip.
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    assert view.get_selected_page().get_tooltip() == "web · ~/work/shop"


def test_a_terminal_whose_shell_is_gone_passes_on_its_folder(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "unknown-key").touch()
    desktop.press("Alt+t")
    wait_until(lambda: "The connection to web ended." in labels(window))
    (vm / "unknown-key").unlink()
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[1:] == ["shop · web", "shop · web", "[shop · web]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))


def test_a_terminal_starts_in_the_folder_that_the_page_went_to(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("u")
    wait_until(lambda: page(window) == "/home/work:")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop · web", "[work · web]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work'}\n" in terminal(window))


def test_a_folder_name_is_never_a_command(boxes, open_window, desktop, code_server):
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x"'
    vm = boxes.vm("local", "web", f"work/{name}")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "pwned")
    wait_until(lambda: page(window) == f"/home/work/{name}:")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", f"{name} · web", f"[{name} · web]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work' / name}\n" in terminal(window))
    assert not list(vm.rglob("pwned"))


def test_a_terminal_has_the_colour_of_its_vm(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: tabs(window) == [("shop · web", PALETTE[0]), ("shop · web", PALETTE[0])])
    desktop.press("Alt+1")
    wait_until(lambda: "web" in rows(window))
    pick_colour(window, desktop, "web", "No colour")
    wait_until(lambda: tabs(window) == [("shop · web", None), ("shop · web", None)])


def test_the_projects_open_no_terminal(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    desktop.press("Alt+t")
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    assert searched(window) == "shop"
    assert tab_order(window) == ["[Projects]"]


def test_says_when_ssh_fails_and_connects_again(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "unknown-key").touch()
    desktop.press("Alt+t")
    wait_until(lambda: "The connection to web ended." in labels(window))
    assert "Host key verification failed." in terminal(window)
    (vm / "unknown-key").unlink()
    button(window, "Connect again").activate()
    wait_until(lambda: prompted(window))
    wait_until(lambda: "The connection to web ended." not in labels(window))
    # What ssh said stays, above the new shell.
    assert "Host key verification failed." in terminal(window)


def test_connects_again_to_a_terminal_as_it_was_before_the_lost_connection(
    boxes, open_window, desktop, code_server
):
    """An editor's screen of its own, its hidden cursor and its mouse go with the connection."""
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo before")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    enter(desktop, r"printf '\e[?1049h\e[?25l\e[?1000h%s\n' edit''ing; exit 255")
    wait_until(lambda: "The connection to web ended." in labels(window))
    assert "before" not in terminal(window)
    button(window, "Connect again").activate()
    wait_until(lambda: prompted(window))
    assert "\nbefore\n" in terminal(window)
    assert "editing" not in terminal(window)


def test_closing_the_tab_ends_the_shell(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = Path("/proc", (vm / "shell").read_text().strip())
    assert shell.exists()
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    view.close_page(view.get_selected_page())
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not shell.exists())


def test_copies_and_pastes_with_ctrl_shift(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo copied")
    wait_until(lambda: "\ncopied\n" in terminal(window))
    shown_terminal(window).select_all()
    desktop.press("Ctrl+Shift+c")
    clipboard = Gdk.Display.get_default().get_clipboard()
    wait_until(lambda: "copied" in clipboard_text(clipboard))
    clipboard.set_content(
        Gdk.ContentProvider.new_for_bytes(
            "text/plain;charset=utf-8", GLib.Bytes.new(b"echo pasted")
        )
    )
    desktop.press("Ctrl+Shift+v")
    # Once the clipboard was read, which takes a moment.
    wait_until(lambda: terminal(window).rstrip().endswith("echo pasted"))
    desktop.press("Enter")
    wait_until(lambda: "\npasted\n" in terminal(window))


def shown_terminal(window: Window) -> Vte.Terminal:
    return next(w for w in widgets(window) if isinstance(w, Vte.Terminal))


def clipboard_text(clipboard: Gdk.Clipboard) -> str:
    read: list[str] = []

    def done(clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            read.append(clipboard.read_text_finish(result) or "")
        except GLib.Error as e:  # empty, before the key arrived
            read.append(f"unreadable: {e.message}")

    clipboard.read_text_async(None, done)
    wait_until(lambda: read)
    return read[0]


def test_keys_that_move_the_focus_elsewhere_stay_in_the_terminal(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = window.get_focus()
    assert isinstance(shell, Vte.Terminal)
    for keys in ("Tab", "Shift+Tab", "Ctrl+Tab", "Ctrl+Shift+Tab"):
        desktop.press(keys)
    desktop.press("Ctrl+c")  # whatever bash made of them
    # Typed ahead of the shell, which may still be completing, Ctrl+C garbles the keys around it.
    wait_until(lambda: "^C" in terminal(window) and prompted(window))
    enter(desktop, "echo still here")
    wait_until(lambda: "\nstill here\n" in terminal(window))
    assert window.get_focus() == shell


def test_a_terminal_zooms_with_the_pages(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Ctrl+=")
    # A new terminal starts at the zoom.
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert shell.get_font_scale() == 1.1
    height = shell.get_char_height()
    desktop.press("Ctrl+=")
    wait_until(lambda: shell.get_font_scale() == 1.2 and shell.get_char_height() > height)
    # A key in another tab zooms it too.
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+0")
    wait_until(lambda: shell.get_font_scale() == 1)
