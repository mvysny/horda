"""The whole window, on a real compositor and with real keys. Only the boxes and VMs are folders."""

import contextlib
import os
import re
import shutil
import signal
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest

from horda import state
from horda.boxes import LOCAL, VM, State, at
from horda.code_server import local_port
from horda.ui.window import Window
from tests.code_server import CodeServer
from tests.desktop import wait_until

from gi.repository import Adw, Gtk, WebKit  # isort: skip - after horda.ui, which picks the versions


@pytest.fixture(scope="module")
def app() -> Adw.Application:
    app = Adw.Application(application_id="local.HordaTest")
    app.register()
    return app


@pytest.fixture
def state_path(tmp_path: Path) -> Path:
    return tmp_path / "state" / "state.json"


@pytest.fixture
def open_window(app, state_path, boxes):
    windows = []

    def open_with(*hosts: str) -> Window:
        """Opens Horda as if these boxes had been added before."""
        if hosts:
            state.save(state_path, [at(host) for host in hosts])
        window = Window(app, state_path)
        windows.append(window)
        window.present()
        wait_until(window.is_active)
        return window

    yield open_with
    for window in windows:
        window.destroy()


@pytest.fixture
def code_server():
    servers = []

    def serve(vm: Path, **settings: str | None) -> CodeServer:
        servers.append(CodeServer(vm, **settings))
        return servers[-1]

    yield serve
    for server in servers:
        server.stop()


def widgets(parent: Gtk.Widget) -> Iterator[Gtk.Widget]:
    """Everything visible below a widget, top to bottom."""
    child = parent.get_first_child()
    while child is not None:
        if child.get_mapped():
            yield child
            yield from widgets(child)
        child = child.get_next_sibling()


def rows(window: Window) -> dict[str, str]:
    """The VMs or the folders, whichever are shown, with what is said about each."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {row.get_title(): row.get_subtitle() for row in shown}


def labels(window: Window) -> str:
    return "\n".join(w.get_label() for w in widgets(window) if isinstance(w, Gtk.Label))


def meters(window: Window) -> str:
    return " ".join(w.get_text() for w in widgets(window) if isinstance(w, Gtk.ProgressBar))


def button(window: Window, name: str) -> Gtk.Button:
    """A visible button with this label or tooltip."""
    buttons = (w for w in widgets(window) if isinstance(w, Gtk.Button))
    return next(b for b in buttons if name in (b.get_label() or b.get_tooltip_text() or ""))


def focus_new_box(window: Window) -> None:
    next(w for w in widgets(window) if isinstance(w, Adw.EntryRow)).grab_focus()


def test_shows_the_vms_of_this_computer_and_of_other_boxes(boxes, open_window):
    boxes.vm("local", "web", "work/shop")
    boxes.vm("tower", "phone", "work/camera", "music")
    boxes.vm("tower", "attic", state="off")
    window = open_window("tower")
    wait_until(
        lambda: (
            rows(window)
            == {"web": "running · 2 folders", "attic": "off", "phone": "running · 3 folders"}
        )
    )
    assert "This computer" in labels(window) and "tower" in labels(window)


def test_without_virsh_this_computer_is_no_box(boxes, open_window):
    boxes.vm("tower", "web")
    window = open_window("tower")
    wait_until(lambda: "web" in rows(window))
    assert "This computer" not in labels(window)


def test_shows_how_busy_a_box_is(boxes, open_window):
    boxes.box("tower")
    window = open_window("tower")
    wait_until(lambda: re.fullmatch(r"CPU \d+% RAM [\d.]+ of \d+ GiB", meters(window)))
    assert "No VMs" in labels(window)


def test_typing_finds_folders_in_all_vms(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop", "work/api", ".config/shop")
    boxes.vm("tower", "phone", "work/shopping")
    window = open_window("tower")
    wait_until(lambda: len([about for about in rows(window).values() if "folders" in about]) == 2)
    desktop.type("shp")
    wait_until(
        lambda: (
            rows(window)
            == {"shop": "web · ~/work/shop", "shopping": "phone on tower · ~/work/shopping"}
        )
    )
    desktop.type("x")
    wait_until(lambda: rows(window) == {} and "No such folder" in labels(window))
    desktop.press("Escape")
    wait_until(lambda: "web" in rows(window))


def test_typing_notices_new_folders(boxes, open_window, desktop):
    home = boxes.vm("local", "web", "work") / "home"
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "running · 1 folder"})
    (home / "work" / "shop").mkdir()
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_starts_a_vm_and_finds_its_folders(boxes, open_window, desktop):
    boxes.vm("tower", "web", "work/shop", state="off")
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "off"})
    button(window, "Start").grab_focus()
    desktop.press("Enter")
    wait_until(lambda: rows(window) == {"web": "running · 2 folders"})
    # The button had the focus and is gone; typing still searches.
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_says_why_a_vm_does_not_start(boxes, open_window, desktop):
    (boxes.vm("tower", "web", state="off") / "cannot-start").touch()
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "off"})
    button(window, "Start").grab_focus()
    desktop.press("Enter")
    wait_until(lambda: "didn't start: error: Failed to start" in rows(window)["web"])


def test_waits_for_a_vm_that_is_still_booting(boxes, open_window):
    web = boxes.vm("tower", "web", "work")
    address = (web / "address").read_text()
    (web / "address").write_text("")
    window = open_window("tower")
    wait_until(lambda: "no network address yet" in rows(window).get("web", ""))
    (web / "address").write_text(address)
    wait_until(lambda: rows(window) == {"web": "running · 1 folder"})


def test_one_unreachable_vm_or_box_does_not_hide_the_others(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    shutil.rmtree(boxes.vm("local", "phone") / "home")
    window = open_window("attic")
    wait_until(lambda: "Could not resolve hostname attic" in labels(window))
    wait_until(lambda: "Connection refused" in rows(window).get("phone", ""))
    wait_until(lambda: rows(window)["web"] == "running · 2 folders")
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    assert "attic: ssh: Could not resolve hostname attic" in labels(window)
    assert "phone: ssh: connect to host" in labels(window)


def test_shows_what_virsh_complains_about(boxes, open_window):
    (boxes.box("tower") / "broken").touch()
    window = open_window("tower")
    wait_until(lambda: "error: failed to connect to the <hypervisor>" in labels(window))


def test_adds_a_box_and_remembers_it(boxes, open_window, desktop, state_path):
    boxes.vm("tower", "web", "work/shop")
    window = open_window()
    focus_new_box(window)
    desktop.type("tower")
    desktop.press("Enter")
    wait_until(lambda: rows(window) == {"web": "running · 2 folders"})
    assert state.load(state_path) == [at("tower")]
    # The focus went back, so typing searches again.
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_refuses_a_box_it_can_not_add(boxes, open_window, desktop, state_path):
    boxes.box("tower")
    window = open_window("tower")
    focus_new_box(window)
    desktop.type("tower")
    desktop.press("Enter")
    wait_until(lambda: "tower is in the list already" in labels(window))
    desktop.type(";")
    desktop.press("Enter")
    wait_until(lambda: "“tower;” is not a hostname" in labels(window))
    assert state.load(state_path) == [at("tower")]


def test_forgets_a_box(boxes, open_window, desktop, state_path):
    boxes.vm("tower", "web")
    window = open_window("tower")
    wait_until(lambda: "web" in rows(window))
    button(window, "Forget tower").grab_focus()
    desktop.press("Enter")
    wait_until(lambda: "web" not in rows(window))
    assert state.load(state_path) == []


def test_a_folder_name_is_never_markup(boxes, open_window, desktop):
    boxes.vm("local", "<i>web", "work/<b>bold & co")
    window = open_window()
    wait_until(lambda: "<i>web" in labels(window) and "2 folders" in labels(window))
    desktop.type("bold")
    wait_until(lambda: "<b>bold & co" in labels(window))


def test_does_not_overwrite_a_state_it_can_not_read(open_window, state_path):
    state_path.parent.mkdir()
    state_path.write_text("<b>")
    window = open_window()
    wait_until(lambda: f"read {state_path}" in labels(window))
    assert state_path.read_text() == "<b>"


def page(window: Window) -> str:
    """The title of the web page that is shown."""
    return next((w.get_title() for w in widgets(window) if isinstance(w, WebKit.WebView)), "")


def open_folder(window: Window, desktop, name: str) -> None:
    wait_until(lambda: "running" in str(rows(window)) and "looking" not in str(rows(window)))
    desktop.type(name)
    desktop.press("Enter")


@pytest.mark.parametrize("box", ["local", "tower"])
def test_opens_a_folder_logged_in(boxes, open_window, desktop, code_server, box):
    server = code_server(boxes.vm(box, "web", "work/shop & co"))
    window = open_window("tower")
    # Enter comes long before the folders are found: it opens what was typed, when it is there.
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop & co:")
    assert server.logins == 1
    # The page has the keyboard.
    desktop.type("hi")
    wait_until(lambda: page(window) == "/home/work/shop & co:hi")


def test_opens_a_folder_without_a_password(boxes, open_window, desktop, code_server):
    server = code_server(boxes.vm("local", "web", "work/shop"), password=None)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert server.logins == 0


def test_keys_change_the_tab_even_from_a_page(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    for name in ("shop", "api"):
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+1")
        wait_until(lambda: "web" in rows(window))
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+Right")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+Left")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    # Opened again, it is the tab from before.
    desktop.press("Alt+1")
    wait_until(lambda: "web" in rows(window))
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_lost_connection_comes_back_under_the_page(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("x")
    os.kill(int((vm / "forwarding").read_text()), signal.SIGKILL)
    wait_until(lambda: "web: " in labels(window) and "Trying again" in labels(window))
    assert page(window) == "/home/work/shop:x"
    wait_until(lambda: "Trying again" not in labels(window), 10)
    assert page(window) == "/home/work/shop:x"


def test_says_when_code_server_does_not_run(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm).stop()
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: "code-server doesn't answer at 127.0.0.1:" in labels(window))
    assert "Is its service running?" in labels(window)
    shutil.rmtree(vm / "home" / ".config")
    code_server(vm)
    # Another port, so it takes a new connection to learn about it.
    os.kill(int((vm / "forwarding").read_text()), signal.SIGKILL)
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_says_when_there_is_no_code_server(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: "config.yaml: No such file or directory" in labels(window))


def test_never_sends_the_password_to_another_program(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    server = code_server(vm)
    uuid = (vm / "uuid").read_text().strip()
    with socket.create_server(("127.0.0.1", local_port(VM(LOCAL, uuid, "web", State.OFF)))):
        window = open_window()
        open_folder(window, desktop, "shop")
        wait_until(lambda: "Address already in use" in labels(window))
    assert server.logins == 0
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_a_link_opens_in_the_normal_browser(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("l")
    opened = boxes.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/docs?a=1&b\n"


def test_a_page_can_not_put_files_on_this_computer(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("d")
    wait_until(lambda: "Horda doesn't download files" in labels(window))


def web_processes() -> set[str]:
    """The processes that run pages for this test, but not those that just ended."""
    children = Path(f"/proc/self/task/{os.getpid()}/children").read_text().split()
    running = set()
    for pid in children:
        with contextlib.suppress(FileNotFoundError, ProcessLookupError):
            if b"WebKitWebProcess" in Path("/proc", pid, "cmdline").read_bytes():
                running.add(pid)
    return running


def test_closing_the_last_tab_of_a_vm_ends_its_page_and_its_ssh(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    ssh = Path("/proc", (vm / "forwarding").read_text().strip())
    assert ssh.exists()
    assert web_processes()
    button(window, "Close Tab").activate()
    wait_until(lambda: "web" in rows(window))
    wait_until(lambda: not ssh.exists())
    wait_until(lambda: not web_processes())


def test_an_unknown_key_is_refused_with_advice(boxes, open_window):
    (boxes.vm("tower", "web") / "unknown-key").touch()
    window = open_window("tower")
    wait_until(lambda: "Host key verification failed" in rows(window).get("web", ""))
    assert "accept it, once, in a terminal: ssh -J tower -o HostName=" in rows(window)["web"]
