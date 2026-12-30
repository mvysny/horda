"""Orca's tab, in the whole window: the button in a VM's row, and the page that it opens, paired."""

import pytest
from PySide6.QtWebEngineCore import qWebEngineChromiumVersion

from horda import folders
from horda.code_server import APP_PORTS, FIRST_APP_PORT, can_listen
from horda.orca import stays_paired
from tests.support.desktop import wait_until
from tests.support.window import (
    button,
    close,
    fetch,
    from_menu,
    labels,
    menu,
    menu_closed,
    open_menu,
    open_terminal,
    page,
    prompted,
    rows,
    shown,
    tab_order,
    takes_keys,
    toasts,
    waiting,
    zoom,
)

# Ubuntu 26.04's engine doesn't keep the page's key, so there the page is paired each time.
STAYS_PAIRED = stays_paired(qWebEngineChromiumVersion())
LATER = "paired before" if STAYS_PAIRED else "paired by a link"


def open_orca(window, says: str = "paired by a link") -> None:
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    wait_until(lambda: page(window) == says and takes_keys(window))


def test_the_button_opens_the_page_paired_in_the_vm_s_own_group(hosts, open_window, desktop, orca):
    vm = hosts.vm("tower", "web", "work/shop")
    server = orca(vm).start()
    hosts.vm("tower", "phone", "work/camera")
    window = open_window()
    wait_until(lambda: len(rows(window)) == 2 and shown(window, "Orca"))
    open_orca(window)
    assert tab_order(window) == ["Projects", "[Orca]"]
    selected = window.tabs.selected()
    assert selected is not None and selected.tooltip == "web on tower\nOrca"
    # The link is for Horda's own port, not Orca's.
    [address] = server.links
    here = int(address.removeprefix("127.0.0.1:"))
    assert FIRST_APP_PORT <= here < FIRST_APP_PORT + APP_PORTS and here != server.port
    desktop.type("hi")
    wait_until(lambda: page(window) == "paired by a linkhi")
    desktop.press("Ctrl+=")
    wait_until(lambda: zoom(window) == 1.1)
    # The button again shows the same tab; a terminal opens in the home folder beside it.
    desktop.press("Alt+Home")
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    wait_until(lambda: tab_order(window) == ["Projects", "[Orca]"])
    open_terminal(window, desktop)
    assert tab_order(window)[:2] == ["Projects", "Orca"] and len(tab_order(window)) == 3
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[Orca]")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: "Orca" not in tab_order(window) and can_listen(here))


def test_a_page_that_was_paired_is_still_once_horda_starts_again(
    hosts, open_window, desktop, orca, state_path
):
    server = orca(hosts.vm("tower", "web")).start()
    window = open_window()
    open_orca(window)
    close(window)
    window = open_window()
    open_orca(window, LATER)
    assert len(server.links) == (1 if STAYS_PAIRED else 2)


def test_an_engine_that_does_not_keep_the_page_s_key_pairs_it_each_time(
    hosts, open_window, orca, monkeypatch
):
    monkeypatch.setattr("horda.ui.orca_tab.qWebEngineChromiumVersion", lambda: "134.0.6998.208")
    server = orca(hosts.vm("tower", "web")).start()
    for times in (1, 2):
        window = open_window()
        open_orca(window)
        assert len(server.links) == times
        close(window)


def test_pairs_the_page_again_from_the_menu_which_has_the_line_there_alone(
    hosts, open_window, desktop, orca
):
    server = orca(hosts.vm("tower", "web")).start()
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    open_menu(window, desktop)
    assert not any("Pair" in line for line in menu(window))
    desktop.press("Escape")
    menu_closed(window)
    open_orca(window)
    close(window)
    window = open_window()
    open_orca(window, LATER)
    links = len(server.links)
    open_menu(window, desktop)
    assert menu(window)[-1] == "Pair Orca Again R"
    desktop.press("Escape")
    menu_closed(window)
    from_menu(window, desktop, "r")
    wait_until(lambda: len(server.links) == links + 1, 10)
    wait_until(lambda: page(window) == "paired by a link", 10)


def test_pairing_again_finds_an_orca_that_listens_elsewhere_now(hosts, open_window, desktop, orca):
    server = orca(hosts.vm("tower", "web")).start()
    window = open_window()
    open_orca(window)
    before = server.port
    server.end()
    server.start()
    assert server.port != before
    from_menu(window, desktop, "r")
    wait_until(lambda: len(server.links) == 2, 10)
    wait_until(lambda: page(window) == "paired by a link", 10)
    assert server.links[0] != server.links[1]


def test_pairing_again_with_an_orca_that_was_stopped_says_so_and_waits_for_it(
    hosts, open_window, desktop, orca, monkeypatch
):
    monkeypatch.setattr("horda.server.RETRY_SECONDS", 0.2)
    server = orca(hosts.vm("tower", "web")).start()
    window = open_window()
    open_orca(window)
    server.end()
    from_menu(window, desktop, "r")
    wait_until(lambda: "web on tower: Orca doesn't run. To start it" in labels(window), 10)
    assert page(window) == ""
    server.start()
    wait_until(lambda: page(window) == "paired by a link", 10)


def test_try_again_finds_an_orca_that_listens_elsewhere_now(hosts, open_window, orca):
    vm = hosts.vm("tower", "web")
    server = orca(vm).start()
    (vm / "orca-refuses").write_text("Not now.")
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    wait_until(lambda: "didn't let Horda in: Not now." in labels(window), 10)
    server.end()
    server.start()
    (vm / "orca-refuses").unlink()
    button(window, "Try again").click()
    wait_until(lambda: page(window) == "paired by a link", 10)


def test_the_button_is_there_also_if_the_login_shell_greets(hosts, open_window, orca):
    vm = hosts.vm("tower", "web")
    orca(vm).start()
    (vm / "greeting").write_text("Welcome to web!\n")
    open_orca(open_window())


def test_no_button_for_a_greeting_alone(hosts, open_window):
    vm = hosts.vm("tower", "web")
    (vm / "greeting").write_text("Nothing was found\n")
    window = open_window()
    wait_until(lambda: "folder" in rows(window).get("web", "") and not waiting(window))
    assert not shown(window, "Orca")


def test_the_button_is_there_also_if_the_folders_can_not_be_listed(
    hosts, open_window, orca, monkeypatch
):
    orca(hosts.vm("tower", "web", "work/shop")).start()
    monkeypatch.setattr(folders, "MOST_LISTED", 10)
    window = open_window()
    wait_until(lambda: "so Horda stopped it" in rows(window).get("web", ""))
    open_orca(window)


def test_the_button_comes_back_with_a_vm_that_starts_again(hosts, open_window, orca):
    vm = hosts.vm("tower", "web")
    orca(vm)
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    (vm / "state").write_text("off\n")
    wait_until(lambda: shown(window, "Start") and not shown(window, "Orca"))
    (vm / "state").write_text("running\n")
    wait_until(lambda: shown(window, "Orca"))


def test_the_button_comes_once_orca_was_installed_in_a_terminal(hosts, open_window, desktop, orca):
    vm = hosts.vm("tower", "web")
    window = open_window()
    wait_until(lambda: shown(window, "Terminal") and "0 folders" in rows(window)["web"])
    assert not shown(window, "Orca")
    button(window, "Terminal").click()
    wait_until(lambda: prompted(window), 10)
    orca(vm)
    desktop.press("Alt+Home")
    wait_until(lambda: shown(window, "Orca"))


def test_waits_for_an_orca_that_does_not_run_and_says_how_to_start_it(
    hosts, open_window, orca, monkeypatch
):
    monkeypatch.setattr("horda.server.RETRY_SECONDS", 0.2)
    server = orca(hosts.vm("tower", "web"))
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    wait_until(lambda: "web on tower: Orca doesn't run. To start it" in labels(window))
    assert "\norca-ide serve service install --port 6768 --bind 127.0.0.1" in labels(window)
    server.start()
    wait_until(lambda: page(window) == "paired by a link", 10)


def test_says_why_orca_gave_no_link_and_tries_again(hosts, open_window, orca):
    vm = hosts.vm("tower", "web")
    orca(vm).start()
    (vm / "orca-refuses").write_text("The pairing <registry> is unavailable.")
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    said = "Orca in web on tower didn't let Horda in: The pairing <registry> is unavailable."
    wait_until(lambda: said in labels(window), 10)
    (vm / "orca-refuses").unlink()
    button(window, "Try again").click()
    wait_until(lambda: page(window) == "paired by a link", 10)


def test_an_orca_without_a_page_says_so(hosts, open_window, orca):
    orca(hosts.vm("tower", "web"), page=False).start()
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Orca").click()
    wait_until(lambda: "web on tower: its Orca has no page" in labels(window))


def test_a_toast_says_when_other_machines_may_reach_it(hosts, open_window, desktop, orca):
    server = orca(hosts.vm("tower", "web"), address="0.0.0.0").start()
    window = open_window()
    open_orca(window)
    [said] = toasts(window)
    assert said.startswith("Orca in web on tower listens on 0.0.0.0, so other VMs may reach it too")
    assert said.endswith(f"\norca-ide serve service install --port {server.port} --bind 127.0.0.1")


@pytest.mark.parametrize("key", ["l", "a"], ids=["link", "app"])
def test_a_link_opens_in_the_normal_browser_and_an_app_at_a_port_of_horda_s(
    hosts, open_window, desktop, orca, key
):
    server = orca(hosts.vm("tower", "web")).start()
    window = open_window()
    open_orca(window)
    desktop.type(key)
    opened = hosts.root / "opened"
    wait_until(opened.exists)
    address = opened.read_text().removeprefix("open ").strip()
    if key == "l":
        assert address == "https://example.com/issue"
    else:
        assert address.endswith("/app/?x=1") and f":{server.port}/" not in address
        assert fetch(address) == b"the app"


def test_the_button_goes_with_the_vm(hosts, open_window, orca):
    vm = hosts.vm("tower", "web")
    orca(vm)
    window = open_window()
    wait_until(lambda: shown(window, "Orca"))
    button(window, "Shut down").click()
    wait_until(lambda: waiting(window) and not shown(window, "Orca"))
    (vm / "state").write_text("off\n")
    wait_until(lambda: shown(window, "Start"))
    assert not shown(window, "Orca")
