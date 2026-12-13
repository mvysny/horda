"""The whole window, on a real compositor and with real keys. Only the VMs are folders."""

from collections.abc import Iterator

import pytest

from horda.ui.window import Window
from tests.desktop import wait_until

from gi.repository import Adw, Gtk  # isort: skip - after horda.ui, which picks the versions


@pytest.fixture(scope="module")
def app() -> Adw.Application:
    app = Adw.Application(application_id="local.HordaTest")
    app.register()
    return app


@pytest.fixture
def open_window(app, tmp_path):
    windows = []

    def open_with(config: str | None) -> Window:
        path = tmp_path / "config.toml"
        if config is not None:
            path.write_text(config)
        window = Window(app, path)
        windows.append(window)
        window.present()
        wait_until(window.is_active)
        return window

    yield open_with
    for window in windows:
        window.destroy()


def widgets(parent: Gtk.Widget) -> Iterator[Gtk.Widget]:
    """Everything visible below a widget, top to bottom."""
    child = parent.get_first_child()
    while child is not None:
        if child.get_mapped():
            yield child
            yield from widgets(child)
        child = child.get_next_sibling()


def rows(window: Window) -> list[str]:
    return [w.get_title() for w in widgets(window) if isinstance(w, Adw.ActionRow)]


def labels(window: Window) -> str:
    return "\n".join(w.get_label() for w in widgets(window) if isinstance(w, Gtk.Label))


TWO_VMS = '[[vm]]\nname = "web"\n[[vm]]\nname = "phone"\n'


def test_lists_the_projects_of_every_vm_by_name(vm_with, open_window):
    vm_with("web", "work/shop", "work/api")
    vm_with("phone", "work/camera")
    window = open_window(TWO_VMS)
    wait_until(lambda: rows(window) == ["api", "camera", "shop"])


def test_typing_narrows_the_list(vm_with, open_window, desktop):
    vm_with("web", "work/shop", "work/api")
    window = open_window('[[vm]]\nname = "web"')
    wait_until(lambda: len(rows(window)) == 2)
    desktop.type("SHO")
    wait_until(lambda: rows(window) == ["shop"])
    desktop.type("x")
    wait_until(lambda: rows(window) == [] and "No such project" in labels(window))


def test_one_unreachable_vm_does_not_hide_the_others(vm_with, open_window):
    vm_with("web", "work/shop")
    window = open_window(TWO_VMS)
    wait_until(lambda: "phone: ssh: Could not resolve hostname phone" in labels(window))
    wait_until(lambda: rows(window) == ["shop"])


def test_a_folder_name_is_never_markup(vm_with, open_window):
    vm_with("web", "work/<b>bold & co")
    window = open_window('[[vm]]\nname = "web"')
    wait_until(lambda: "<b>bold & co" in labels(window))


def test_without_a_config_it_shows_how_to_write_one(open_window):
    window = open_window(None)
    wait_until(lambda: "[[vm]]" in labels(window))
