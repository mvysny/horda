"""A file whose path a terminal shows, opened in the IDE tab."""

import subprocess
from pathlib import Path

import pytest

from horda.opening import NO_FILE, File, find_command, parse_found, readings
from horda.ui.window import Window
from tests.python.test_terminal_tab import HAND, close_shown, enter, open_shop, pause, shift_click
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import Hosts
from tests.support.window import (
    labels,
    new_terminal,
    open_folder,
    page,
    point_at_text,
    pointer,
    prompted,
    tab_order,
    terminal,
    toasts,
    underlined,
)


@pytest.mark.parametrize(
    ("text", "files"),
    [
        ("/srv/a.py", [File("/srv/a.py")]),
        ("/srv/a.py:42", [File("/srv/a.py:42"), File("/srv/a.py", 42)]),
        ("/srv/a.py:42:5", [File("/srv/a.py:42:5"), File("/srv/a.py", 42)]),
        ("/srv/a.py:42:import", [File("/srv/a.py:42:import"), File("/srv/a.py", 42)]),
        ("/srv/a.py:42-50", [File("/srv/a.py:42-50"), File("/srv/a.py", 42)]),
        ("file://web/srv/a%20%231.png", [File("/srv/a #1.png")]),
        ("file:nothing", []),
    ],
)
def test_reads_a_path_as_a_file_or_a_line_of_one(text, files):
    assert readings((text,)) == files


def test_finds_the_first_file_that_is_there_whatever_its_name_is(tmp_path):
    # A name is data, never a command; `sh` is whichever the client machine has.
    odd = tmp_path / "$(touch evil) \\ \"a\" 'b' #1 50%.png"
    odd.touch()
    (tmp_path / "folder").mkdir()

    def ask(*files: File) -> tuple[int, bytes]:
        command = find_command(files)
        assert "'" not in command and "\\" not in command  # see ssh.in_sh
        environment = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
        answer = subprocess.run(
            ["sh", "-c", command], env=environment, cwd=tmp_path, capture_output=True
        )
        assert not answer.stderr
        return answer.returncode, answer.stdout

    gone = File(str(tmp_path / "gone"))
    there = [gone, File(str(tmp_path / "folder")), File(f"~/{odd.name}", 42)]
    status, output = ask(*there)
    assert status == 0
    assert parse_found(there, output) == File(str(odd), 42)
    assert ask(gone) == (NO_FILE, b"")
    assert not (tmp_path / "evil").exists()


def test_finds_a_relative_path_in_the_first_folder_that_has_it(tmp_path):
    for path in ("now/a.py", "home/shop/a.py", "home/shop/b.py", "srv $(x)/c.py"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).touch()

    def found(name: str, first: str) -> File | None:
        files = [File(f"{name}:3"), File(name, 3)]
        command = find_command(files, ["shop", str(tmp_path / "srv $(x)")], first)
        assert "'" not in command and "\\" not in command  # see ssh.in_sh
        environment = {"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin"}
        answer = subprocess.run(["sh", "-c", command], env=environment, capture_output=True)
        assert not answer.stderr
        return None if answer.returncode == NO_FILE else parse_found(files, answer.stdout)

    now = f'echo "{tmp_path}/now"'
    assert found("a.py", now) == File(f"{tmp_path}/now/a.py", 3)
    assert found("a.py", "true") == File(f"{tmp_path}/home/shop/a.py", 3)
    assert found("./b.py", now) == File(f"{tmp_path}/home/shop/b.py", 3)
    assert found("../now/a.py", now) == File(f"{tmp_path}/now/a.py", 3)
    assert found("c.py", now) == File(f"{tmp_path}/srv $(x)/c.py", 3)
    assert found("and/or", now) is None


@pytest.mark.parametrize("output", [b"", b"7 /home/dev", b"x /home/dev", b"0 home"])
def test_an_answer_that_makes_no_sense_is_no_file(output):
    with pytest.raises(ValueError):
        parse_found([File("~/a.png")], output)


@pytest.fixture
def picture(hosts: Hosts) -> Path:
    """Outside every project, as in Claude Code's temp folder; short, so that it doesn't wrap."""
    path = hosts.tmux / "pic.png"
    path.touch()
    return path


def show(window: Window, desktop: Desktop, vm: Path, *lines: object) -> None:
    """Has the terminal that is shown print these lines."""
    (vm / "home/said").write_text("".join(f"{line}\n" for line in lines))
    wait_until(lambda: prompted(window))
    enter(desktop, "cat ~/said")
    wait_until(lambda: f"\n{lines[-1]}\n" in terminal(window))


def shift_click_at(window: Window, desktop: Desktop, text: str) -> None:
    shift_click(desktop, point_at_text(window, desktop, text))


def test_shift_click_on_a_path_opens_the_file_in_the_ide_tab_and_shows_it(
    hosts, open_window, desktop, code_server, picture
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/a.py").touch()
    server = code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    show(window, desktop, vm, picture, "~/work/shop/a.py:42:5")
    shift_click_at(window, desktop, "pic.png")
    wait_until(lambda: page(window) == f"/home/work/shop:<{picture}>")
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]
    # At its line, in the same page, which isn't loaded anew.
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    shift_click_at(window, desktop, "a.py")
    home = vm / "home"
    wait_until(lambda: page(window).endswith(f"<{picture}><{home}/work/shop/a.py:42>"))
    # Nothing of Horda's stays in code-server's list, nor was anything opened on the client machine.
    assert list(server.sockets.listed.values()) == [f"{home}/work/shop"]
    assert not (hosts.root / "opened").exists()


def test_a_relative_path_opens_from_the_folder_that_the_shell_is_in_or_the_project(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    shop = vm / "home/work/shop"
    (shop / "src").mkdir()
    (shop / "src/inner.py").touch()
    (shop / "README.md").touch()
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cd src")
    show(window, desktop, vm, "Update(README.md)", "inner.py:7", "gone/or.py")
    shift_click_at(window, desktop, "gone/or")
    wait_until(lambda: "There is no file gone/or.py in web on tower" in toasts(window))
    shift_click_at(window, desktop, "inner.py")
    wait_until(lambda: page(window) == f"/home/work/shop:<{shop}/src/inner.py:7>")
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    shift_click_at(window, desktop, "README")
    wait_until(lambda: page(window).endswith(f"<{shop}/README.md>"))


def test_says_that_there_is_no_such_file_and_stays(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    show(window, desktop, vm, "/srv/gone.png")
    shift_click_at(window, desktop, "gone.png")
    wait_until(lambda: "There is no file /srv/gone.png in web on tower" in toasts(window))
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]


def test_a_path_that_wrapped_after_a_margin_opens_from_either_line(
    hosts, open_window, desktop, code_server
):
    # As Claude Code wraps one that is longer than its line; only the VM knows that it is one path.
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    columns = int(hosts.tmux_in(vm, "display-message", "-p", "#{window_width}"))
    name = f"{hosts.tmux}/{'a' * (columns - len(str(hosts.tmux)))}/first-second.png"
    Path(name).parent.mkdir()
    Path(name).touch()
    (vm / "home/work/shop/said").write_text(f"  {name[: columns - 4]}\n  {name[columns - 4 :]}\n")
    enter(desktop, "cat said")
    wait_until(lambda: "second.png" in terminal(window))
    shift_click_at(window, desktop, "second.png")
    wait_until(lambda: page(window) == f"/home/work/shop:<{name}>")
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    shift_click_at(window, desktop, "/aaaaaaaa")
    wait_until(lambda: page(window) == f"/home/work/shop:<{name}><{name}>")


def test_opens_in_the_worktrees_window_also_when_the_projects_came_later(
    hosts, open_window, desktop, code_server, picture
):
    # code-server then names the project's window for the worktree's folder, which is inside it.
    vm = hosts.vm("tower", "web", "work/shop", "work/shop/.claude/worktrees/fix")
    server = code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("t")  # VS Code opens the worktree's folder in a new window
    worktree = "/home/work/shop/.claude/worktrees/fix"
    wait_until(lambda: page(window) == f"{worktree}:")
    wait_until(lambda: len(server.sockets.listed) == 2)
    new_terminal(window, desktop)
    show(window, desktop, vm, picture)
    terminals = tab_order(window)
    # The project's tab, closed and opened again, has the newest window.
    desktop.press("Alt+1")
    wait_until(lambda: page(window).startswith("/home/work/shop:"))
    close_shown(window)
    desktop.press("Alt+Home")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: len(server.sockets.listed) == 3)
    before = dict(server.sockets.listed)
    assert list(before.values())[-1] == f"{vm}/home/work/shop"
    desktop.press("Alt+3")
    wait_until(lambda: tab_order(window) == terminals)
    shift_click_at(window, desktop, "pic.png")
    wait_until(lambda: page(window) == f"{worktree}:<{picture}>")
    # code-server's list is as it was, in its order too.
    assert list(server.sockets.listed.items()) == list(before.items())


def test_opens_the_ide_tab_first_if_it_was_closed_and_not_in_the_window_that_it_left(
    hosts, open_window, desktop, code_server, picture
):
    # code-server keeps the window of a page that is gone for hours, and takes a file for it.
    vm = hosts.vm("tower", "web", "work/shop")
    server = code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    show(window, desktop, vm, picture)
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: len(server.sockets.listed) == 1)
    close_shown(window)
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    shift_click_at(window, desktop, "pic.png")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])
    wait_until(lambda: page(window) == f"/home/work/shop:<{picture}>")


def test_says_what_the_vm_lacks_to_open_a_file(hosts, open_window, desktop, code_server, picture):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    show(window, desktop, vm, picture)
    (hosts.bin / "curl").unlink()
    shift_click_at(window, desktop, "pic.png")
    wait_until(lambda: f"code-server in web on tower didn't open {picture}: " in labels(window))
    assert "curl" in labels(window)
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]


def test_a_link_that_a_program_set_to_a_file_opens_it_in_the_ide_tab(
    hosts, open_window, desktop, code_server, picture
):
    vm = hosts.vm("tower", "web", "work/shop")
    said = f"\x1b]8;;file://{picture}\x1b\\the picture\x1b]8;;\x1b\\ here\n"
    (vm / "home/work/shop/said").write_text(said)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cat said")
    wait_until(lambda: "\nthe picture here" in terminal(window))
    shift_click_at(window, desktop, "the picture")
    wait_until(lambda: page(window) == f"/home/work/shop:<{picture}>")
    assert not (hosts.root / "opened").exists()


def test_the_path_under_the_pointer_is_underlined_while_shift_is_held_as_an_address_is(
    hosts, open_window, desktop, code_server, picture
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    columns = int(hosts.tmux_in(vm, "display-message", "-p", "#{window_width}"))
    # The last path ends near the edge, and may go on in the next line, for all that Horda knows.
    edge = f"{'x' * (columns - 14)} src/shop.py"
    address = "https://example.com/docs"
    show(window, desktop, vm, f"See {picture}, or {address}.", edge, "and then it stopped")
    shell = point_at_text(window, desktop, address)
    wait_until(lambda: (underlined(shell) or ("",))[0] == address)
    _, below = underlined(shell)
    point_at_text(window, desktop, str(picture))
    wait_until(lambda: underlined(shell) is None)
    with desktop.holding("Shift"):
        wait_until(lambda: underlined(shell) == (str(picture), below))
    wait_until(lambda: underlined(shell) is None)
    point_at_text(window, desktop, "src/shop.py")
    with desktop.holding("Shift"):
        wait_until(lambda: underlined(shell) == ("src/shop.py", below))


def test_shift_shows_a_path_and_a_click_alone_is_the_programs(
    hosts, open_window, desktop, code_server, picture
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    show(window, desktop, vm, picture, f"file://{picture.parent}/./pic.png")
    shell = point_at_text(window, desktop, f"{picture.parent}/pic.png")
    with desktop.holding("Shift"):
        wait_until(lambda: pointer(shell) == HAND)
    desktop.button(True)  # tmux's
    desktop.button(False)
    pause(0.5)
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]
    shift_click(desktop, shell)
    wait_until(lambda: page(window) == f"/home/work/shop:<{picture}>")
    # An address that qtermwidget finds itself is the VM's file too, never the client machine's.
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    shift_click_at(window, desktop, "/./pic.png")
    wait_until(lambda: page(window).count("pic.png>") == 2)
    assert not (hosts.root / "opened").exists()
