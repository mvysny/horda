"""The whole window, on a real compositor and with real keys. Only the boxes and VMs are folders."""

import itertools
import os
import re
import shutil
import signal
import socket
import sys
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import pytest
import shiboken6
from PySide6.QtCore import QPoint, QStandardPaths, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QToolButton, QWidget

from horda import sandbox, state
from horda.boxes import LOCAL, VM, State, at
from horda.code_server import APP_PORTS, FIRST_APP_PORT, can_listen, local_port
from horda.colours import PALETTE
from horda.desktop_entry import CHECKOUT, entry
from horda.gpu import Gpu
from horda.recent import Opened
from horda.ui import preferences, projects_tab, vm_row
from horda.ui.terminal_tab import terminal_icon
from horda.ui.title_bar import close_icon
from horda.ui.toasts import Toast
from horda.ui.window import Window
from tests.desktop import Desktop, wait_until
from tests.window import (
    band_tinge,
    bands,
    button,
    click,
    close,
    colour_dialog,
    dots,
    fetch,
    focus,
    groups,
    label_inks,
    label_of,
    labels,
    labels_in,
    loaded,
    meters,
    new_box,
    new_terminal,
    open_folder,
    open_menu,
    open_tabs,
    page,
    page_process,
    pick,
    pick_colour,
    pills,
    preferences_closed,
    preferences_dialog,
    prompted,
    row,
    rows,
    scroll,
    scrolled,
    search,
    searched,
    shown,
    shown_group,
    tab,
    tab_keys,
    tab_order,
    tabs,
    tinge,
    tip,
    titles,
    toasts,
    waiting,
    web_processes,
    wheeled,
    widgets,
    zoom,
)


def focus_new_box(window: Window) -> None:
    new_box(window).setFocus()


def test_tells_gnome_its_icon_through_a_desktop_entry_of_this_checkout(open_window):
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    entries = Path(data) / "applications"
    entries.mkdir(parents=True, exist_ok=True)
    (entries / "local.HordaTest.desktop").write_text(entry(Path("/a/checkout/elsewhere")))
    open_window()
    assert (entries / "local.HordaTest.desktop").read_text() == entry(CHECKOUT)


def test_shows_the_vms_of_this_computer_and_of_other_boxes(boxes, open_window):
    boxes.vm("local", "web", "work/shop")
    boxes.vm("tower", "phone", "work/camera", "music")
    boxes.vm("tower", "attic", state="off")
    window = open_window("tower")
    wait_until(
        lambda: (
            rows(window)
            == {"web": "Running · 2 folders", "attic": "Off", "phone": "Running · 3 folders"}
        )
    )
    assert "This computer" in labels(window) and "tower" in labels(window)


def test_without_virsh_this_computer_is_no_box(boxes, open_window):
    boxes.vm("tower", "web")
    window = open_window("tower")
    wait_until(lambda: "web" in rows(window))
    assert "This computer" not in labels(window)


def test_the_projects_stay_in_the_middle_as_wide_as_they_read_well(boxes, open_window):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    # Room to spare, in one column.
    assert projects_tab.WIDTH + 50 < window.width() < projects_tab.SIDE_BY_SIDE
    for part in (search(window), row(window, "web")):
        # Once laid out: a new row is shown a moment before.
        wait_until(lambda part=part: part.width() > 100)
        x = part.mapTo(window, QPoint()).x()
        assert projects_tab.WIDTH - 10 < part.width() <= projects_tab.WIDTH
        assert abs(x + part.width() / 2 - window.width() / 2) <= 1


def test_shows_how_busy_a_box_is(boxes, open_window):
    boxes.box("tower")
    window = open_window("tower")
    said = rf"CPU [\d.]+ of {os.cpu_count()} cores? RAM [\d.]+ of \d+ GiB"
    wait_until(lambda: re.fullmatch(said, meters(window)))
    assert "No VMs" in labels(window)


def test_shows_which_vm_keeps_its_box_busy(boxes, open_window):
    web = boxes.vm("tower", "web")
    (web / "cores").write_text("3")
    boxes.vm("tower", "phone")
    boxes.vm("tower", "attic", state="off")
    window = open_window("tower")

    def used(name: str) -> list[str]:
        return [said for said in labels_in(row(window, name)) if "cores" in said]

    wait_until(lambda: "web" in rows(window) and used("web") == ["3.0 cores"])
    assert (used("phone"), used("attic")) == (["0.0 cores"], [])
    (web / "state").write_text("off\n")
    wait_until(lambda: used("web") == [])


def test_typing_finds_folders_in_all_vms(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop", "work/api", ".config/shop")
    boxes.vm("tower", "phone", "work/shopping")
    window = open_window("tower")
    wait_until(lambda: len([about for about in rows(window).values() if "folders" in about]) == 2)
    desktop.type("shp")
    wait_until(
        lambda: (
            rows(window)
            == {"shop": "~/work/shop [web]", "shopping": "~/work/shopping [phone on tower]"}
        )
    )
    desktop.type("x")
    wait_until(lambda: rows(window) == {} and "No such folder" in labels(window))
    desktop.press("Escape")
    wait_until(lambda: "web" in rows(window))


def test_escape_goes_back_from_the_matches_too(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"))
    desktop.press("Escape")
    wait_until(lambda: "web" in rows(window))
    # The focus went back, so typing searches again.
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_the_chosen_match_stays_chosen_while_the_vms_change(
    boxes, open_window, desktop, code_server, monkeypatch
):
    monkeypatch.setattr(vm_row, "RETRY_SECONDS", 0)  # a VM that doesn't answer is asked at once
    code_server(boxes.vm("local", "web", "work/shop", "work/shed"))
    phone = boxes.vm("local", "phone")
    shutil.rmtree(phone / "home")
    window = open_window()
    wait_until(lambda: "Connection refused" in rows(window).get("phone", ""))
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    desktop.type("sh")
    wait_until(lambda: "shed" in rows(window))
    chosen = row(window, "shed")
    chosen.setFocus()
    # Asked again, and refused as before: nothing changed.
    refused = boxes.root / "refused"
    tries = refused.read_text().count("\n")
    wait_until(lambda: refused.read_text().count("\n") > tries + 1)
    assert focus() is chosen
    # It answers, with another match.
    (phone / "home" / "work" / "shell").mkdir(parents=True)
    wait_until(lambda: "shell" in rows(window))
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shed:")


def test_typing_notices_new_folders(boxes, open_window, desktop):
    home = boxes.vm("local", "web", "work") / "home"
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 1 folder"})
    (home / "work" / "shop").mkdir()
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_starts_a_vm_and_opens_its_folder(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("tower", "web", "work/shop", state="off"))
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Off"})
    assert shown(window, "Terminal")
    button(window, "Start").setFocus()
    desktop.press("Enter")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    assert shown(window, "Terminal")
    # The button had the focus and is gone; typing still searches, and Enter opens.
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    assert searched(window) == "shop"
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")


def test_says_why_a_vm_does_not_start(boxes, open_window, desktop):
    (boxes.vm("tower", "web", state="off") / "cannot-start").touch()
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Off"})
    button(window, "Start").setFocus()
    desktop.press("Enter")
    wait_until(lambda: "It didn't start: error: Failed to start" in rows(window)["web"])
    assert rows(window)["web"].startswith("Off · It didn't start")
    assert shown(window, "Start") and not waiting(window)


def test_a_vm_that_ends_at_once_can_be_started_again(boxes, open_window, desktop):
    # Off before the start and off at the next report: nothing changed but the row.
    (boxes.vm("tower", "web", state="off") / "ends-at-once").touch()
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Off"})
    start = button(window, "Start")
    start.setFocus()
    desktop.press("Enter")
    wait_until(lambda: rows(window) == {"web": "Off · Starting…"})
    assert waiting(window) and not shown(window, "Start")
    wait_until(lambda: rows(window) == {"web": "Off"})
    assert start.isVisible() and not waiting(window)


def test_shuts_a_vm_down_and_waits_until_it_is_off(boxes, open_window, desktop):
    web = boxes.vm("tower", "web", "work/shop")
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    assert not waiting(window)
    button(window, "Shut down").setFocus()
    desktop.press("Enter")
    wait_until(lambda: (web / "asked-to-shut-down").exists())
    assert rows(window) == {"web": "Running · Shutting down…"} and waiting(window)
    assert not shown(window, "Terminal")
    # Asked, and the VM takes its time: a VM that ignores it may be asked again.
    wait_until(lambda: shown(window, "Shut down"))
    assert rows(window) == {"web": "Running · Shutting down…"} and waiting(window)
    # Reported as neither running nor off: nothing to ask any more.
    (web / "state").write_text("in shutdown\n")
    wait_until(lambda: rows(window) == {"web": "Paused or shutting down · Shutting down…"})
    assert waiting(window) and not shown(window, "Shut down")
    (web / "state").write_text("off\n")
    wait_until(lambda: rows(window) == {"web": "Off"})
    assert not waiting(window)
    button(window, "Start").setFocus()
    desktop.press("Enter")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})


def test_says_why_a_vm_does_not_shut_down(boxes, open_window, desktop):
    (boxes.vm("tower", "web", "work/shop") / "cannot-shut-down").touch()
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    shutdown = button(window, "Shut down")
    shutdown.setFocus()
    desktop.press("Enter")
    wait_until(lambda: "It didn't shut down: error: Failed to shutdown" in rows(window)["web"])
    assert rows(window)["web"].startswith("Running · 2 folders\n") and not waiting(window)
    assert shutdown.isVisible()


def test_a_paused_vm_says_so_and_offers_nothing(boxes, open_window):
    boxes.vm("tower", "web", state="paused")
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Paused or shutting down · Paused or shutting down"})
    assert not shown(window, "Start") and not shown(window, "Shut down")
    assert not shown(window, "Terminal")


def vm_id(vm: Path) -> str:
    """As VM.id has it."""
    uuid = (vm / "uuid").read_text().strip()
    return uuid if vm.parent.name == "local" else f"{uuid}@{vm.parent.name}"


def test_the_folders_opened_last_come_first(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    for name in ("shop", "api", "shop"):
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+Home")
    wait_until(lambda: list(rows(window))[:3] == ["shop", "api", "web"])
    assert rows(window)["api"] == "~/work/api [web]"
    # Kept, and two keys away.
    close(window)
    window = open_window()
    wait_until(lambda: list(rows(window))[:2] == ["shop", "api"])
    desktop.press("Tab")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")


def test_down_goes_from_the_search_to_the_first_row_and_up_back(
    boxes, open_window, desktop, code_server, state_path
):
    web = boxes.vm("local", "web", "work/shop", "work/shelf")
    code_server(web)
    state.update(
        state_path, lambda saved: replace(saved, recent=[Opened(vm_id(web), "work/shelf")])
    )
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    assert focus() is search(window)
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "shelf"))
    desktop.press("Up")
    wait_until(lambda: focus() is search(window))
    # While searching, to the best match: Enter there opens it, as it would in the search.
    desktop.type("shop")
    wait_until(lambda: groups(window) == [("", ["shop"])])
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "shop"))
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")


def test_the_boxes_go_beside_the_projects_in_a_wide_window(boxes, open_window, desktop, state_path):
    web = boxes.vm("local", "web", "work/shop", "work/shelf")
    state.update(
        state_path, lambda saved: replace(saved, recent=[Opened(vm_id(web), "work/shelf")])
    )
    window = open_window(wide=True)
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")

    def place(title: str) -> QPoint:
        return row(window, title).mapTo(window, QPoint())

    wait_until(lambda: place("web").x() > place("shelf").x() + row(window, "shelf").width())
    # The matches take the place of the recent folders alone: the VMs stay in sight.
    desktop.type("shop")
    wait_until(lambda: rows(window) == {"shop": "~/work/shop [web]", "web": "Running · 3 folders"})
    desktop.press("Escape")
    wait_until(lambda: "shelf" in rows(window))
    # Narrower, the boxes go below the projects.
    window.resize(projects_tab.SIDE_BY_SIDE - 100, window.height())

    def below() -> bool:
        web, shelf = place("web"), place("shelf")
        return web.x() == shelf.x() and web.y() > shelf.y()

    wait_until(below)


def test_the_keys_go_through_the_projects_before_the_boxes_beside_them(
    boxes, open_window, desktop, state_path
):
    """The first VM's row is higher up than the first recent folder's, which has the search above
    it: the keys still go down the projects first, as they read."""
    web = boxes.vm("local", "web", "work/shop", "work/shelf")
    state.update(
        state_path,
        lambda saved: replace(
            saved, recent=[Opened(vm_id(web), "work/shop"), Opened(vm_id(web), "work/shelf")]
        ),
    )
    window = open_window(wide=True)
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    for title in ("shop", "shelf", "web"):
        desktop.press("Down")
        wait_until(lambda title=title: focus() is row(window, title))
    desktop.press("Up")
    wait_until(lambda: focus() is row(window, "shelf"))
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "web"))
    desktop.press("Shift+Tab")
    wait_until(lambda: focus() is row(window, "shelf"))


def test_leaves_out_a_recent_folder_that_is_gone(boxes, open_window, state_path):
    web = boxes.vm("local", "web", "work/shop")
    recent = [
        Opened(vm_id(web), "work/shop"),
        Opened(vm_id(web), "work/api"),
        Opened("0-gone", "work/old"),
    ]
    state.update(state_path, lambda saved: replace(saved, recent=recent))
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    assert list(rows(window)) == ["shop", "web"]


def test_keeps_a_recent_folder_inside_a_project(boxes, open_window, state_path):
    web = boxes.vm("local", "web", "work/shop/.git", "work/shop/api")
    state.update(
        state_path,
        lambda saved: replace(
            saved, recent=[Opened(vm_id(web), "work/shop/api"), Opened(vm_id(web), "work/old/api")]
        ),
    )
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    assert list(rows(window)) == ["api", "web"]


def test_a_recent_folder_starts_its_vm_and_its_tab_waits_until_it_booted(
    boxes, open_window, desktop, code_server, state_path
):
    web = boxes.vm("tower", "web", "work/shop", state="off")
    code_server(web)
    address = (web / "address").read_text()
    (web / "address").write_text("")  # it boots, and has none yet
    state.update(state_path, lambda saved: replace(saved, recent=[Opened(vm_id(web), "work/shop")]))
    window = open_window("tower")
    wait_until(lambda: rows(window).get("shop") == "~/work/shop · off [web on tower]")
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"), instead=focus)
    desktop.press("Enter")
    # It once waited in vain in CI, which didn't say for what: a key, or the VM's start.
    wait_until(
        lambda: "web on tower is booting up…\nit has no network address yet" in labels(window),
        instead=lambda: (titles(window), focus(), rows(window), labels(window)),
    )
    # Opened again while it boots, it is the same tab.
    desktop.press("Alt+Home")
    wait_until(lambda: rows(window).get("shop") == "~/work/shop [web on tower]")
    # The focus is back in the search, not in the row: there, Tab would go on to the box.
    assert focus() is search(window)
    desktop.press("Tab")
    desktop.press("Enter")
    wait_until(lambda: "booting up" in labels(window))
    assert titles(window) == ["shop"]
    (web / "address").write_text(address)
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_says_why_the_vm_of_a_recent_folder_does_not_start(
    boxes, open_window, desktop, code_server, state_path
):
    web = boxes.vm("local", "web", "work/shop", state="off")
    code_server(web)
    (web / "cannot-start").touch()
    state.update(state_path, lambda saved: replace(saved, recent=[Opened(vm_id(web), "work/shop")]))
    window = open_window()
    wait_until(lambda: "shop" in rows(window))
    desktop.press("Tab")
    desktop.press("Enter")
    wait_until(lambda: "web didn't start: error: Failed to start domain" in labels(window))
    (web / "cannot-start").unlink()
    button(window, "Try again").click()
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_says_when_it_can_not_keep_a_recent_folder(boxes, open_window, desktop, state_path):
    boxes.vm("local", "web", "work/shop")
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: tabs(window))
    desktop.press("Alt+Home")
    wait_until(lambda: "folders opened last are gone once Horda ends: [Errno 21]" in labels(window))
    assert "shop" in rows(window)


def test_delete_or_the_x_forgets_a_recent_folder_at_once(boxes, open_window, desktop, state_path):
    web = boxes.vm("local", "web", "work/shop", "work/api", "work/docs")
    shop, api, docs = (Opened(vm_id(web), f"work/{name}") for name in ("shop", "api", "docs"))
    state.update(state_path, lambda saved: replace(saved, recent=[shop, api, docs]))
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 4 folders")
    assert list(rows(window)) == ["shop", "api", "docs", "web"]

    # With the keys: the next one takes its place, and the focus, so Delete goes on down the list.
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"))
    desktop.press("Delete")
    wait_until(lambda: list(rows(window)) == ["api", "docs", "web"])
    assert focus() is row(window, "api")
    assert state.read(state_path).recent == [api, docs]

    # With the pointer: the focus stays where it was. Once the new rows are laid out, as the
    # pointer goes by where they are, and a hand is slower than the window.
    def laid_out() -> bool:
        api, docs = (row(window, name) for name in ("api", "docs"))
        top = api.mapTo(window, QPoint()).y()
        return docs.mapTo(window, QPoint()).y() >= top + api.height() > 0

    wait_until(laid_out)
    click(window, desktop, button(window, "Forget docs"))
    wait_until(lambda: list(rows(window)) == ["api", "web"])
    assert focus() is row(window, "api")
    assert state.read(state_path).recent == [api]

    # The last one: the group is gone, the focus is back in the search, and letters find folders,
    # none of them a recent one.
    desktop.press("Delete")
    wait_until(lambda: list(rows(window)) == ["web"])
    assert focus() is search(window)
    assert state.read(state_path).recent == []
    desktop.type("api")
    wait_until(lambda: groups(window) == [("", ["api"])])

    # Kept.
    close(window)
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 4 folders")
    assert list(rows(window)) == ["web"]


def test_the_recent_matches_come_first_and_not_again_after_them(
    boxes, open_window, desktop, code_server, state_path
):
    web = boxes.vm("local", "web", "work/shop", "work/shelf")
    code_server(web)
    attic = boxes.vm("local", "attic", "work/shell", state="off")
    state.update(
        state_path,
        lambda saved: replace(
            saved, recent=[Opened(vm_id(attic), "work/shell"), Opened(vm_id(web), "work/shelf")]
        ),
    )
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    desktop.type("sh")
    # Of two as good matches the one in the running VM first, though the other is newer.
    wait_until(
        lambda: groups(window) == [("Recent", ["shelf", "shell"]), ("Other folders", ["shop"])]
    )
    assert rows(window)["shell"] == "~/work/shell · off [attic]"

    # Down goes on from the recent ones to the others; once they are laid out, as Horda goes by
    # where they are, and a hand is slower than the window.
    def laid_out() -> bool:
        shell, shop = (row(window, name) for name in ("shell", "shop"))
        top = shell.mapTo(window, QPoint()).y()
        return shop.mapTo(window, QPoint()).y() >= top + shell.height() > 0

    wait_until(laid_out)
    desktop.press("Tab")
    desktop.press("Down")
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "shop"))
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Now it is a recent one too, and the best match.
    desktop.press("Alt+Home")
    desktop.type("sh")
    wait_until(lambda: groups(window) == [("Recent", ["shop", "shelf", "shell"])])
    desktop.type("x")
    wait_until(lambda: groups(window) == [("", [])] and "No such folder" in labels(window))


def test_waits_for_a_vm_that_is_still_booting(boxes, open_window):
    web = boxes.vm("tower", "web", "work")
    address = (web / "address").read_text()
    (web / "address").write_text("")
    window = open_window("tower")
    wait_until(lambda: "no network address yet" in rows(window).get("web", ""))
    (web / "address").write_text(address)
    wait_until(lambda: rows(window) == {"web": "Running · 1 folder"})


def test_keeps_the_folders_of_a_vm_that_does_not_answer_for_a_moment(boxes, open_window, desktop):
    home = boxes.vm("local", "web", "work/shop") / "home"
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    home.rename(home.with_name("away"))
    desktop.type("shop")  # asks every VM again
    wait_until(lambda: "web: ssh: connect to host" in labels(window))
    desktop.press("Escape")
    wait_until(
        lambda: (
            rows(window)
            .get("web", "")
            .startswith("Running · 2 folders, asked again in vain: ssh: connect to host")
        )
    )
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))


def test_a_listing_cut_short_is_no_listing(boxes, open_window):
    (boxes.vm("local", "web", "work/shop", "work/api") / "connection-lost").touch()
    window = open_window()
    wait_until(lambda: "closed by remote host" in rows(window).get("web", ""))
    assert rows(window)["web"].startswith("Running · No folders yet: Connection to")


def test_enter_before_the_vms_answered_opens_the_folder_once_they_did(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("tower", "web", "work/shop")
    code_server(vm)
    (vm / "slow").touch()
    window = open_window("tower")
    desktop.type("shop")
    wait_until(lambda: "Still looking for folders" in labels(window))
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_finds_folders_behind_links(boxes, open_window, desktop):
    vm = boxes.vm("local", "web", "work")
    (vm / "data" / "shop").mkdir(parents=True)
    # Out of the home, and a loop, which find complains about.
    (vm / "home" / "work" / "projects").symlink_to(vm / "data")
    (vm / "home" / "work" / "loop").symlink_to("..")
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 3 folders"})
    desktop.type("shop")
    wait_until(lambda: rows(window) == {"shop": "~/work/projects/shop [web]"})


def test_projects_come_first_and_the_folders_inside_them_are_left_out(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/acme/billing/.git", "work/acme/billing/billing-core")
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 3 folders"})
    desktop.type("acme")
    wait_until(lambda: list(rows(window)) == ["billing", "acme"])


def test_one_unreachable_vm_or_box_does_not_hide_the_others(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    shutil.rmtree(boxes.vm("local", "phone") / "home")
    window = open_window("attic")
    wait_until(lambda: "Could not resolve hostname attic" in labels(window))
    wait_until(lambda: "Connection refused" in rows(window).get("phone", ""))
    wait_until(lambda: rows(window)["web"] == "Running · 2 folders")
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
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    assert state.read(state_path).boxes == [at("tower")]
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
    assert state.read(state_path).boxes == [at("tower")]


def test_forgets_a_box(boxes, open_window, desktop, state_path):
    boxes.vm("tower", "web")
    window = open_window("tower")
    wait_until(lambda: "web" in rows(window))
    pick(window, desktop, "More for tower", "Forget tower")
    wait_until(lambda: "web" not in rows(window))
    assert state.read(state_path).boxes == []


def test_two_fingers_scroll_projects_too(boxes, open_window, desktop):
    """Window._touchpad hands on a page's scroll alone: Qt would give one it sent on to the row
    under the pointer, never to the list around it."""
    for n in range(25):
        boxes.vm("local", f"vm{n:02}")
    window = open_window()
    wait_until(lambda: "vm24" in rows(window))
    scroll(window, desktop, row(window, "vm03"), 100)
    wait_until(lambda: scrolled(window) > 0)


def test_a_folder_name_is_never_markup(boxes, open_window, desktop, code_server):
    """Nor are the tooltips that name it: Qt shows one as markup if it starts like some."""
    code_server(boxes.vm("local", "<i>web", "work/<b>bold & co"))
    window = open_window()
    wait_until(lambda: "<i>web" in labels(window) and "2 folders" in labels(window))
    assert tip(button(window, "The colour of")) == "The colour of <i>web's tabs"
    desktop.type("bold")
    wait_until(lambda: "<b>bold & co" in labels(window))
    desktop.press("Enter")
    wait_until(lambda: titles(window) == ["<b>bold & co"])
    assert tip(tab(window, "<b>bold & co")) == "<i>web · ~/work/<b>bold & co"
    desktop.press("Alt+Home")
    wait_until(lambda: "<b>bold & co" in rows(window))
    forget = tip(button(window, "Forget <b>bold"))
    assert forget == "Forget <b>bold & co; nothing changes in the VM"


def test_does_not_overwrite_a_state_it_can_not_read(open_window, state_path):
    state_path.parent.mkdir()
    state_path.write_text("<b>")
    window = open_window()
    wait_until(lambda: f"read {state_path}" in labels(window))
    assert state_path.read_text() == "<b>"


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


def test_says_at_each_tab_whose_page_runs_without_the_sandbox(
    boxes, open_window, desktop, code_server, monkeypatch
):
    monkeypatch.delenv(sandbox.SKIP)  # which every other test sets, see conftest
    code_server(boxes.vm("local", "web", "work/shop", "work/blog", "work/wiki"))
    window = open_window()

    def opened(name: str) -> None:
        """Waits until the folder's page loaded, and a moment more: Qt says that it loaded a
        little after the page says that it isn't loading any more."""
        wait_until(lambda: page(window) == f"/home/work/{name}:" and loaded(window), 10)
        moment = time.monotonic() + 0.5
        wait_until(lambda: time.monotonic() > moment)

    open_folder(window, desktop, "shop")
    opened("shop")
    missing = sandbox.problem(page_process(window))
    if missing is None:  # natively on Fedora, where pages have the whole sandbox: see conftest
        assert toasts(window) == []
        return
    said = [
        f"The page of web runs without Chromium's whole sandbox: its process {missing.lacks}."
        " Should the VM break out of the page, it could reach your files. Horda's README says"
        " how to give pages the sandbox, under Install."
    ]
    wait_until(lambda: toasts(window) == said)

    def open_another(name: str) -> None:
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
        open_folder(window, desktop, name)
        opened(name)

    # Another tab while the toast shows: one toast still.
    open_another("blog")
    assert toasts(window) == said
    # Once it is closed, the next tab says it again.
    toast = next(w for w in widgets(window) if isinstance(w, Toast))
    toast.findChild(QToolButton).click()
    wait_until(lambda: toasts(window) == [])
    open_another("wiki")
    wait_until(lambda: toasts(window) == said)


def test_says_once_a_run_what_every_page_in_a_flatpak_lacks(boxes, open_window):
    boxes.vm("local", "web")
    window = open_window()
    web = VM(at("tower"), "web", "1111", State.RUNNING)
    known = sandbox.judged(["network"], True, inside=True)
    assert known is not None and known.known
    window._unsandboxed(web, known)
    wait_until(lambda: len(toasts(window)) == 1)
    assert "shares Horda's network namespace. So it is with every page" in toasts(window)[0]
    toast = next(w for w in widgets(window) if isinstance(w, Toast))
    toast.findChild(QToolButton).click()
    wait_until(lambda: toasts(window) == [])
    window._unsandboxed(web, known)
    assert toasts(window) == []
    # Anything more is said all the same.
    worse = sandbox.judged(["file", "network"], True, inside=True)
    assert worse is not None
    window._unsandboxed(web, worse)
    wait_until(lambda: len(toasts(window)) == 1)


def test_says_once_for_each_vm_what_to_change_in_its_code_servers_settings(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"), address="0.0.0.0")
    code_server(boxes.vm("local", "phone", "work/camera"))
    code_server(boxes.vm("local", "attic", "work/diary"), port=8080)
    window = open_window()

    def said(listens: str, change: str) -> str:
        return (
            f"code-server in {listens} too. Set {change} in ~/.config/code-server/config.yaml"
            " there: Horda reaches it all the same. Then restart it in a terminal there, which ends"
            " what runs in code-server's own terminals:\n"
            "sudo systemctl restart code-server@$USER"
        )

    def open_next(name: str) -> None:
        """Once its page is there, what its tab has to say of its code-server was said."""
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
        open_folder(window, desktop, name)
        wait_until(lambda: page(window) == f"/home/work/{name}:", 10)

    open_next("shop")
    exposed = "web listens on 0.0.0.0, so other VMs may reach it"
    assert toasts(window) == [said(exposed, "its address to 127.0.0.1")]
    # It stays until it is closed, and then the VM's next tab doesn't say it again.
    next(w for w in widgets(window) if isinstance(w, Toast)).findChild(QToolButton).click()
    wait_until(lambda: toasts(window) == [])
    open_next("api")
    open_next("camera")  # at 127.0.0.1, and not at 8080
    assert toasts(window) == []
    open_next("diary")
    crowded = "attic listens on port 8080, which many web apps want"
    assert toasts(window) == [said(crowded, "its port to another, such as 5000")]


def test_a_command_in_a_toast_can_be_copied_and_then_the_page_has_the_keys_again(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"), port=8080)
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    toast = next(w for w in widgets(window) if isinstance(w, Toast))
    said = toast.findChild(QLabel)
    click(window, desktop, said)
    wait_until(lambda: focus() is said)
    command = "sudo systemctl restart code-server@$USER"
    said.setSelection(said.text().index(command), len(command))
    desktop.press("Ctrl+c")
    wait_until(lambda: QApplication.clipboard().text() == command)
    click(window, desktop, toast.findChild(QToolButton))
    wait_until(lambda: toasts(window) == [])
    desktop.press("z")
    wait_until(lambda: page(window) == "/home/work/shop:z")


def test_keys_change_the_tab_even_from_a_page(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    for name in ("shop", "api"):
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
    # Alt and a digit go to the tab of that place.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+Right")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+Left")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    # A digit that no tab has changes nothing; Alt+0 is Projects, as Alt+Home is.
    desktop.press("Alt+3")
    desktop.press("Alt+0")
    wait_until(lambda: tab_order(window)[0] == "[Projects]")
    # Opened again, it is the tab from before.
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_alt_0_puts_the_focus_in_the_search_wherever_it_was_in_projects(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop")
    # Left from the new box's hostname, where the tab view would give the focus back.
    focus_new_box(window)
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    desktop.press("Alt+0")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    assert focus() is search(window)
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:")


def test_alt_and_a_digit_show_the_tab_of_that_place_whose_digit_its_tab_shows(
    boxes, open_window, desktop, code_server
):
    """Counted across the groups, Projects 0; a group's label shows none. A tab that closes gives
    its digit to the next."""
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    wait_until(lambda: tab_keys(window) == ["0:", "1:", "2:", "3:"])
    wait_until(lambda: bands(window) == ["shop | IDE [>_ shop]", "api | IDE"])
    desktop.press("Alt+3")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+2")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: titles(window) == [">_ shop", "api"])
    wait_until(lambda: tab_keys(window) == ["0:", "1:", "2:"])
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/api:")


def test_the_tenth_tab_after_projects_and_those_after_it_show_no_digit(
    boxes, open_window, desktop, code_server
):
    names = ("ant", "bee", "cat", "dog", "eel", "fox", "gnu", "hen", "jay", "kea")
    code_server(boxes.vm("local", "web", *(f"work/{name}" for name in names)))
    window = open_window()
    open_tabs(window, desktop, *names)
    wait_until(lambda: tab_keys(window) == [*(f"{digit}:" for digit in range(10)), ""])
    desktop.press("Alt+9")
    wait_until(lambda: page(window) == "/home/work/jay:")


def test_with_the_switch_ctrl_tab_changes_the_tabs_in_place_of_alt_and_the_arrows(
    boxes, open_window, desktop, code_server, state_path
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    switch = preferences_switch(window, desktop, preferences.CTRL_TAB)
    assert not switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: state.read(state_path).ctrl_tab_changes_tabs)
    desktop.press("Escape")
    preferences_closed(window)
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Tab")
    wait_until(lambda: page(window) == "/home/work/api:")
    # Alt with the arrows is the page's again: a shell's words, code-server's split terminal.
    desktop.press("Alt+Left")
    wait_until(lambda: page(window) == "/home/work/api:M-ArrowLeft")
    desktop.press("Ctrl+Shift+Tab")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Shift+Tab")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", "api"])
    close(window)
    window = open_window()
    assert preferences_switch(window, desktop, preferences.CTRL_TAB).isChecked()


def test_ctrl_tab_changes_the_tabs_also_when_the_switch_can_not_be_kept(
    boxes, open_window, desktop, code_server, state_path
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_tabs(window, desktop, "shop")
    state_path.with_suffix(".new").mkdir(parents=True)
    preferences_switch(window, desktop, preferences.CTRL_TAB)
    desktop.press(" ")
    wait_until(lambda: "This is gone once Horda ends: [Errno 21]" in labels(window))
    desktop.press("Escape")
    preferences_closed(window)
    desktop.press("Ctrl+Shift+Tab")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])


def test_a_click_on_a_groups_label_shows_its_first_tab_and_again_the_next(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    click(window, desktop, label_of(window, "api"))
    wait_until(lambda: page(window) == "/home/work/api:")
    click(window, desktop, label_of(window, "shop"))
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    click(window, desktop, label_of(window, "shop"))
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")


def test_a_click_shows_a_tab_and_its_x_or_the_middle_button_closes_one(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api", "work/docs"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api", "docs")
    click(window, desktop, tab(window, "api"))
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/api:x")
    shop = tab(window, "shop")
    click(window, desktop, next(w for w in widgets(shop) if isinstance(w, QToolButton)))
    wait_until(lambda: titles(window) == ["api", "docs"])
    click(window, desktop, tab(window, "docs"), "middle")
    wait_until(lambda: titles(window) == ["api"])
    # The tab that was shown still is, and its page still has the keys.
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/api:xy")


def test_ctrl_alt_w_closes_the_tab_that_is_shown_but_never_projects(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: titles(window) == ["api"])
    desktop.press("Alt+Home")
    wait_until(lambda: tab_order(window)[0] == "[Projects]")
    desktop.press("Ctrl+Alt+w")
    # Once the letter is in the search, Ctrl+Alt+W has been and gone.
    desktop.type("a")
    wait_until(lambda: searched(window) == "a")
    assert tab_order(window) == ["[Projects]", "api"]


def test_closing_the_tab_shown_shows_another_of_its_project_and_with_its_last_the_tab_before(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    wait_until(lambda: prompted(window))
    # code-server is its project's first tab: the one after it there is shown.
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]", "api"])
    # The project's last tab: the tab before it, not another project's after it.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["[Projects]", "api"])


def test_the_tabs_follow_horda_in_the_title_bar_and_wrap_onto_more_rows_a_group_at_a_time(
    boxes, open_window, desktop, code_server
):
    names = ("shop-storefront", "billing-payments", "user-documentation")
    code_server(boxes.vm("local", "web", *(f"work/{name}" for name in names)))
    window = open_window()
    for name in names:
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        new_terminal(window, desktop)
        wait_until(lambda name=name: f"[>_ {name}]" in tab_order(window))
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
    window.resize(700, 500)
    shown = [tab(window, title) for title in ["Projects", *titles(window)]]

    def places() -> list[QPoint]:
        return [shown_tab.mapTo(window, QPoint()) for shown_tab in shown]

    wait_until(lambda: window.width() == 700 and len({place.y() for place in places()}) > 1)
    name = next(w for w in widgets(window) if isinstance(w, QLabel) and w.text() == "Horda")
    assert name.mapTo(window, QPoint()).x() < places()[0].x()
    assert all(place.x() + t.width() <= 700 for t, place in zip(shown, places(), strict=True))
    # A group's label and its tabs on one row.
    for title in names:
        tops = {label_of(window, title).mapTo(window, QPoint()).y()}
        tops |= {tab(window, t).mapTo(window, QPoint()).y() for t in (title, f">_ {title}")}
        assert len(tops) == 1, title
    # Each as wide as its title needs, and no wider.
    for shown_tab in shown:
        assert shown_tab.width() == shown_tab.sizeHint().width()


def test_other_keys_that_change_tabs_elsewhere_go_to_the_page(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    pressed = ""
    for key in ("Home", "End", "Tab", "PageUp", "PageDown"):
        desktop.press(f"Ctrl+{key}")
        pressed += f"^{key}"
        wait_until(lambda pressed=pressed: page(window) == f"/home/work/shop:{pressed}")
    # And Alt with the page keys, which were Horda's once, Shift+Alt with the arrows, which
    # code-server shrinks and expands the selection with, and Alt+W, which finds whole words.
    for keys, written in (
        ("Alt+PageUp", "M-PageUp"),
        ("Alt+PageDown", "M-PageDown"),
        ("Shift+Alt+PageUp", "M-PageUp"),
        ("Shift+Alt+Left", "M-ArrowLeft"),
        ("Shift+Alt+Right", "M-ArrowRight"),
        ("Alt+w", "M-w"),
    ):
        desktop.press(keys)
        pressed += written
        wait_until(lambda pressed=pressed: page(window) == f"/home/work/shop:{pressed}")
    # The page still has the keyboard, also after Ctrl+Shift+Tab.
    desktop.press("Ctrl+Shift+Tab")
    desktop.type("x")
    wait_until(lambda: page(window).endswith("x"))


def test_a_tab_that_connects_in_the_background_leaves_the_keyboard_alone(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    phone = boxes.vm("local", "phone", "work/camera")
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+Home")
    open_folder(window, desktop, "camera")
    wait_until(lambda: "config.yaml: No such file" in labels(window))
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # The next try connects, while the user types in another tab.
    server = code_server(phone)
    wait_until(lambda: server.logins == 1, 10)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_page_asks_nobody_while_ssh_is_down(boxes, open_window, desktop, code_server):
    """Another program could listen on the port then, and get the page's cookie."""
    vm = boxes.vm("local", "web", "work/shop")
    server = code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    os.kill(int((vm / "forwarding").read_text()), signal.SIGKILL)
    wait_until(lambda: "web: " in labels(window) and "Trying again" in labels(window), 10)
    uuid = (vm / "uuid").read_text().strip()
    with socket.create_server(("127.0.0.1", local_port(VM(LOCAL, uuid, "web", State.OFF)))) as it:
        wait_until(lambda: "Address already in use" in labels(window), 10)
        it.setblocking(False)
        with pytest.raises(BlockingIOError):
            it.accept()
    assert not web_processes()
    # A new page, logged in anew.
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    assert server.logins == 2


def test_tries_again_after_a_crash(boxes, open_window, desktop, code_server):
    server = code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    for pid in web_processes():
        os.kill(int(pid), signal.SIGKILL)
    wait_until(lambda: "The page crashed." in labels(window))
    button(window, "Try again").click()
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert server.logins == 2


def test_a_copy_of_a_vm_on_another_box_is_another_vm(boxes, open_window, desktop, code_server):
    """`virsh dumpxml` on one box and `virsh define` on another keep the UUID."""
    tower = boxes.vm("tower", "web", "work/shop")
    attic = boxes.vm("attic", "web", "work/shed")
    (attic / "uuid").write_text((tower / "uuid").read_text())
    servers = [code_server(vm) for vm in (tower, attic)]
    window = open_window("tower", "attic")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+Home")
    open_folder(window, desktop, "shed")
    wait_until(lambda: page(window) == "/home/work/shed:", 10)
    assert [server.logins for server in servers] == [1, 1]


@pytest.fixture
def adwaita():
    """Adwaita's icons, which Qt takes on GNOME; the tests' Qt has hicolor's, none of Horda's."""
    was = QIcon.themeName()
    QIcon.setThemeName("Adwaita")
    terminal_icon.cache_clear()
    close_icon.cache_clear()
    yield
    QIcon.setThemeName(was)
    terminal_icon.cache_clear()
    close_icon.cache_clear()


def test_the_tabs_icons_are_in_the_colour_of_the_text(adwaita, open_window):
    """As GTK draws a symbolic icon, so that a dark style shows them too: Qt draws Adwaita's own
    dark grey."""
    window = open_window()
    text = window.palette().color(QPalette.ColorRole.WindowText).rgb()
    projects = window.tabs.pages()[0].icon
    assert projects is not None
    for icon in (projects, terminal_icon(), close_icon()):
        image = icon.pixmap(16, 16).toImage()
        size = itertools.product(range(image.width()), range(image.height()))
        pixels = [image.pixelColor(x, y) for x, y in size]
        # The opaque ones only: the others' colour comes back from premultiplied alpha, rounded.
        opaque = {pixel.rgb() for pixel in pixels if pixel.alpha() == 255}
        assert opaque == {text}


def test_each_vm_has_a_colour_of_its_own_on_its_groups(
    boxes, open_window, desktop, code_server, state_path
):
    for name in ("web", "phone"):
        code_server(boxes.vm("local", name, f"work/{name}-app"))
    window = open_window()
    # In the order the VMs come, which is by name.
    wait_until(lambda: dots(window) == {"phone": PALETTE[0], "web": PALETTE[1]})
    for name in ("web", "phone"):
        desktop.press("Alt+Home")
        open_folder(window, desktop, f"{name}-app")
        wait_until(lambda name=name: page(window) == f"/home/work/{name}-app:", 10)
    assert tabs(window) == [
        ("web-app", PALETTE[1]),
        ("phone-app", PALETTE[0]),
    ]
    assert sorted(state.read(state_path).colours.values()) == sorted(PALETTE[:2])
    # The group whose tab is shown lies deeper in the VM's colour, and only that one.
    assert shown_group(window) == "phone-app"
    desktop.press("Alt+1")
    wait_until(lambda: shown_group(window) == "web-app")
    # The VM's name on its folders, on a pill tinted as its groups: the recent ones, and the
    # matches.
    desktop.press("Alt+Home")
    wait_until(lambda: pills(window) == {"phone-app": PALETTE[0], "web-app": PALETTE[1]})
    assert shown_group(window) is None
    desktop.type("app")
    wait_until(
        lambda: (
            rows(window)
            == {"phone-app": "~/work/phone-app [phone]", "web-app": "~/work/web-app [web]"}
        )
    )
    assert pills(window) == {"phone-app": PALETTE[0], "web-app": PALETTE[1]}


def test_the_user_changes_the_colour_of_a_vm_or_takes_it_away(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert tabs(window) == [("shop", PALETTE[0])]
    desktop.press("Alt+Home")
    wait_until(lambda: "web" in rows(window))
    pick_colour(window, desktop, "web", "No colour")
    wait_until(lambda: tabs(window) == [("shop", None)] and dots(window) == {"web": None})
    assert pills(window) == {"shop": None}
    pick_colour(window, desktop, "web", "Pick a colour automatically")
    wait_until(lambda: tabs(window) == [("shop", PALETTE[0])])
    assert pills(window) == {"shop": PALETTE[0]}
    pick_colour(window, desktop, "web", "Pick a colour automatically")
    wait_until(lambda: tabs(window) == [("shop", PALETTE[1])])
    # Escape leaves the colour as it was.
    pick_colour(window, desktop, "web", "Choose a colour…")
    dialog = colour_dialog()
    desktop.press("Escape")
    wait_until(lambda: not (shiboken6.isValid(dialog) and dialog.isVisible()))
    assert tabs(window) == [("shop", PALETTE[1])]
    pick_colour(window, desktop, "web", "Choose a colour…")
    dialog = colour_dialog()
    # As the user would type it into the dialog.
    dialog.setCurrentColor(QColor("#123456"))
    dialog.accept()
    wait_until(lambda: tabs(window) == [("shop", "#123456")])
    assert dots(window) == {"web": "#123456"} and pills(window) == {"shop": "#123456"}


def test_a_vm_without_a_colour_gets_none_the_next_time(boxes, open_window, desktop):
    boxes.vm("local", "web")
    window = open_window()
    wait_until(lambda: dots(window) == {"web": PALETTE[0]})
    pick_colour(window, desktop, "web", "No colour")
    wait_until(lambda: dots(window) == {"web": None})
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    assert dots(window) == {"web": None}


def test_says_when_it_can_not_keep_a_colour(boxes, open_window, state_path):
    boxes.vm("local", "web")
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    wait_until(
        lambda: "Its colour is gone once Horda ends: [Errno 21]" in rows(window).get("web", "")
    )
    assert dots(window) == {"web": PALETTE[0]}


def test_ctrl_plus_and_minus_zoom_every_page_and_the_zoom_is_kept(
    boxes, open_window, desktop, code_server, state_path
):
    code_server(boxes.vm("local", "web", "work/shop"))
    code_server(boxes.vm("local", "phone", "work/camera"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and zoom(window) == 1)
    desktop.press("Ctrl+=")
    wait_until(lambda: zoom(window) == 1.1)
    assert "Zoom 110 %" in labels(window)
    # Ctrl++ is Ctrl+Shift+= on a US keyboard.
    desktop.press("Ctrl+Shift+=")
    wait_until(lambda: zoom(window) == 1.2)
    # A new tab starts at it, also of another VM.
    desktop.press("Alt+Home")
    open_folder(window, desktop, "camera")
    wait_until(lambda: page(window) == "/home/work/camera:" and zoom(window) == 1.2, 10)
    # A key in one tab zooms the others.
    desktop.press("Ctrl+-")
    wait_until(lambda: zoom(window) == 1.1)
    desktop.press("Alt+1")
    wait_until(lambda: page(window).startswith("/home/work/shop:") and zoom(window) == 1.1)
    # The pages never saw the keys that zoom, only Shift on its own: they would write ^= or ^-.
    assert page(window) == "/home/work/shop:^Shift"
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/camera:")
    for _ in range(9):
        desktop.press("Ctrl+-")
    wait_until(lambda: zoom(window) == 0.5)
    desktop.press("Ctrl+0")
    wait_until(lambda: zoom(window) == 1)
    desktop.press("Ctrl+=")
    wait_until(lambda: zoom(window) == 1.1)
    assert state.read(state_path).zoom == 1.1
    close(window)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and zoom(window) == 1.1)


def test_says_when_it_can_not_keep_the_zoom(boxes, open_window, desktop, state_path):
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    desktop.press("Ctrl+=")
    wait_until(lambda: "Zoom 110 %, gone once Horda ends: [Errno 21]" in labels(window))


def test_says_when_code_server_does_not_run(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm).stop()
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: "code-server doesn't answer at 127.0.0.1:" in labels(window))
    assert "Is its service running?" in labels(window)
    shutil.rmtree(vm / "home" / ".config")
    code_server(vm)
    # On another port, which Try again reads, and connects anew.
    button(window, "Try again").click()
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_a_new_tab_logs_in_with_a_changed_password(boxes, open_window, desktop, code_server):
    server = code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    server.change_password("a new one")
    desktop.press("Alt+Home")
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:")
    assert server.logins == 2


def two_uuids_with_the_same_port() -> tuple[str, str]:
    """Of VMs on this computer."""
    seen: dict[int, str] = {}
    for i in itertools.count(1000):
        uuid = str(UUID(int=i))
        port = local_port(VM(LOCAL, uuid, "", State.OFF))
        if port in seen:
            return seen[port], uuid
        seen[port] = uuid
    raise AssertionError("unreachable")


def test_two_vms_whose_ports_would_be_the_same_get_ports_of_their_own(
    boxes, open_window, desktop, code_server, state_path
):
    vms = [boxes.vm("local", name, f"work/{name}-app") for name in ("web", "phone")]
    for vm, uuid in zip(vms, two_uuids_with_the_same_port(), strict=True):
        (vm / "uuid").write_text(f"{uuid}\n")
        code_server(vm)
    window = open_window()
    for name in ("web", "phone"):
        desktop.press("Alt+Home")
        open_folder(window, desktop, f"{name}-app")
        wait_until(lambda name=name: page(window) == f"/home/work/{name}-app:", 10)
    assert len(set(state.read(state_path).ports.values())) == 2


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


@pytest.mark.parametrize("by", ["key", "click"])
def test_a_link_opens_in_the_normal_browser(boxes, open_window, desktop, code_server, by):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    if by == "key":
        desktop.type("l")
    else:
        desktop.click()
    # The page tried for more with another window and another address; only the first one opened.
    wait_until(lambda: page(window) == "/home/work/shop:closed")
    opened = boxes.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/docs?a=1&b\n"


def test_a_link_opens_also_when_the_page_asks_a_moment_after_the_key(
    boxes, open_window, desktop, code_server
):
    # As for a link in Claude Code's chat: VS Code opens it once the extension in the VM asked.
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("e")
    opened = boxes.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/issue\n"


def test_a_page_opens_no_window_by_itself(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/pushy"))
    window = open_window()
    open_folder(window, desktop, "pushy")
    wait_until(lambda: page(window) == "/home/work/pushy:refused")


def test_a_page_opens_no_window_long_after_the_key(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("s")
    wait_until(lambda: page(window) == "/home/work/shop:refused", 10)
    assert not (boxes.root / "opened").exists()


def test_a_folder_that_the_page_opens_gets_a_tab_after_the_page(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("w")
    wait_until(lambda: page(window) == "/home/work/shop-wt:")
    # In a group of its own, which came last.
    assert titles(window) == ["shop", "api", "shop-wt"]
    wait_until(lambda: bands(window) == ["shop | IDE", "api | IDE", "shop-wt | [IDE]"])
    assert not (boxes.root / "opened").exists()


def test_a_worktree_inside_a_project_gets_a_group_right_after_the_projects(
    boxes, open_window, desktop, code_server
):
    """Its label names the project, and the worktree under it, as code-server opens it."""
    vm = boxes.vm("local", "web", "work/shop/.git", "work/api/.git", "work/shop/.claude/worktrees")
    code_server(vm)
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("t")
    wait_until(lambda: page(window) == "/home/work/shop/.claude/worktrees/fix:")
    wait_until(lambda: bands(window) == ["shop | IDE", "shop/fix | [IDE]", "api | IDE"])
    # In the text's colour, the worktree paler, though the group came with its tab shown.
    name, under = label_inks(window, "shop/fix")
    assert name > 0.9 and 0.4 < under < 0.8, (name, under)
    new_terminal(window, desktop)
    wait_until(lambda: bands(window) == ["shop | IDE", "shop/fix | IDE [>_ fix]", "api | IDE"])
    # Its band is deeper in the VM's colour than the project's, of the same VM. Its tabs are tinted
    # as the project's, but for the band that shows through them faintly; the one that is shown is
    # in the window's own colour.
    assert shown_group(window) == "shop/fix"
    deeper, band = band_tinge(window, "shop/fix"), band_tinge(window, "shop")
    assert deeper > band + 0.08, (deeper, band)
    shown, other = tinge(window, "shop/fix", "IDE"), tinge(window, "shop", "IDE")
    assert other > 0.1 and abs(shown - other) < 0.03, (shown, other)
    assert abs(tinge(window, "shop/fix", "fix")) < 0.02


def test_the_title_bar_fades_while_another_window_has_the_focus(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    # On Projects, so that neither group's tab is shown.
    wait_until(lambda: bands(window) == ["shop | IDE", "api | IDE"])
    wait_until(lambda: QGuiApplication.focusWindow() is window.windowHandle())
    band, tab = band_tinge(window, "api"), tinge(window, "shop", "IDE")
    ink, _ = label_inks(window, "api")
    assert ink > 0.9, ink
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    # Halfway into the window's colour: the bands, the tabs and the text.
    wait_until(lambda: abs(band_tinge(window, "api") - band / 2) < 0.02)
    assert abs(tinge(window, "shop", "IDE") - tab / 2) < 0.02
    assert label_inks(window, "api")[0] < 0.7
    other.close()
    wait_until(lambda: QGuiApplication.focusWindow() is window.windowHandle())
    wait_until(lambda: abs(band_tinge(window, "api") - band) < 0.02)
    # Alt+T's menu is Horda's own: the bar stays as it is.
    open_menu(window, desktop)
    wait_until(lambda: QGuiApplication.focusWindow() not in (None, window.windowHandle()))
    assert abs(band_tinge(window, "api") - band) < 0.02


def test_an_app_opens_in_the_normal_browser_at_a_port_of_horda_s_own(
    boxes, open_window, desktop, code_server
):
    # As VS Code opens a link to localhost:<port>: at code-server's /proxy/<port>/, whose cookie the
    # normal browser doesn't have. See D_app_ports.
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("p")
    opened = boxes.root / "opened"
    wait_until(opened.exists)
    address = opened.read_text().removeprefix("open ").strip()
    here = urlsplit(address)
    assert (here.hostname, here.path, here.query, here.fragment) == (
        "127.0.0.1",
        "/app/",
        "x=1",
        "top",
    )
    assert here.port is not None and FIRST_APP_PORT <= here.port < FIRST_APP_PORT + APP_PORTS
    assert fetch(address) == b"the app"
    # Again: the port is forwarded already, so it is the same one.
    desktop.type("p")
    wait_until(lambda: len(opened.read_text().splitlines()) == 2)
    assert opened.read_text().splitlines() == [f"open {address}"] * 2
    # It ends with the VM's last tab.
    button(window, "Close Tab").click()
    wait_until(lambda: can_listen(here.port))


def test_says_why_an_app_does_not_open(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    server = code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # The page's own connection stays; the app's is a new one.
    (vm / "refuses-login").touch()
    desktop.type("p")
    said = f"The app at port {server.port} of web didn't open: web: Permission denied"
    wait_until(lambda: said in labels(window))
    assert not (boxes.root / "opened").exists()


def test_a_folder_outside_the_home_gets_no_tab(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("r")
    wait_until(lambda: "in the home of web only, not /" in labels(window))
    assert titles(window) == ["shop"]
    assert not (boxes.root / "opened").exists()


@pytest.mark.parametrize("key", ["d", "f"], ids=["download", "link"])
def test_a_page_can_not_put_files_on_this_computer(boxes, open_window, desktop, code_server, key):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type(key)
    wait_until(lambda: "Horda doesn't download files" in labels(window))
    # The page stays, and still takes keys.
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_page_reads_twenty_pixels_of_touchpad_as_twenty_pixels(
    boxes, open_window, desktop, code_server
):
    """Qt WebEngine on Wayland would read 20 px as two clicks, see Window._touchpad."""
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.point()
    # Once Qt knows the pointer is over the page: before, the wheel goes elsewhere.
    pointed = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > pointed)
    desktop.wheel(1)
    wait_until(lambda: wheeled(window) == -1)
    # A pixel of the finger is a pixel of the page; VS Code reads 20 px as a third of a click.
    desktop.scroll(20)
    wait_until(lambda: wheeled(window) < -1)
    settled = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > settled)
    assert wheeled(window) == pytest.approx(-1 - 40 / 120), wheeled(window)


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
    button(window, "Close Tab").click()
    wait_until(lambda: "web" in rows(window))
    wait_until(lambda: not ssh.exists())
    wait_until(lambda: not web_processes())


def test_an_unknown_key_of_a_box_is_refused_with_advice(boxes, open_window):
    boxes.vm("tower", "web")
    (boxes.box("tower") / "unknown-key").touch()
    window = open_window("tower")
    wait_until(lambda: "Host key verification failed" in labels(window))
    assert "accept it, once, in a terminal: ssh tower" in labels(window)


@pytest.mark.parametrize("only_clean", [False, True])
@pytest.mark.parametrize("filtered", [False, True])
def test_a_vm_is_reached_at_the_address_of_its_filter_not_of_its_lease(
    boxes, open_window, state_path, only_clean, filtered
):
    """`phone` answered DHCP for `web`, whose lease has `phone`'s address now. Without the
    filters, and the switch off, Horda goes there: what the switch off gives up, see D_vm_keys."""
    web = boxes.vm("local", "web", "work/shop")
    phone = boxes.vm("local", "phone", "work/app", "work/game")
    (web / "lease").write_text((phone / "address").read_text())
    if filtered:
        boxes.filter(web)
        boxes.filter(phone)
    state.update(state_path, lambda saved: replace(saved, only_clean_networks=only_clean))
    window = open_window()
    if filtered:
        reached = {"web": "Running · 2 folders", "phone": "Running · 3 folders"}
        wait_until(lambda: rows(window) == reached)
    elif only_clean:
        wait_until(lambda: "Horda doesn't connect" in rows(window).get("web", ""))
    else:
        wait_until(
            lambda: rows(window) == {"web": "Running · 3 folders", "phone": "Running · 3 folders"}
        )


def test_with_the_switch_on_a_vm_that_another_could_pose_as_is_refused_until_it_is_not(
    boxes, open_window, state_path
):
    web = boxes.vm("tower", "web", "work/shop")
    boxes.filter(web)
    phone = boxes.vm("tower", "phone", "work/app")
    boxes.filter(phone, [])
    boxes.bridge_port("tower", "enp3s0")
    state.update(state_path, lambda saved: replace(saved, only_clean_networks=True))
    window = open_window("tower")
    wait_until(lambda: "Horda doesn't connect" in rows(window).get("web", ""))
    assert rows(window)["web"] == (
        "Running · No folders yet: Horda doesn't connect, as another VM could pose as it: phone's"
        " clean-traffic filter has no IP; the port enp3s0 has no clean-traffic filter. virtui's"
        " health check gives every VM a clean-traffic filter with an IP; or the preferences let"
        " Horda connect all the same"
    )
    boxes.filter(phone)
    (boxes.box("tower") / "bridge-ports").unlink()
    reached = {"web": "Running · 2 folders", "phone": "Running · 2 folders"}
    wait_until(lambda: rows(window) == reached, 15)


def test_the_switch_in_the_preferences_counts_from_the_next_connection_and_is_kept(
    boxes, open_window, desktop, state_path
):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"})
    switch = preferences_switch(window, desktop)
    assert not switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: state.read(state_path).only_clean_networks)
    desktop.press("Escape")
    preferences_closed(window)
    # The connection that the row made stays; Horda's next one is refused.
    assert rows(window) == {"web": "Running · 2 folders"}
    close(window)
    window = open_window()
    wait_until(lambda: "web has no clean-traffic filter" in rows(window).get("web", ""))
    assert preferences_switch(window, desktop).isChecked()


def test_says_when_it_can_not_keep_the_switch(boxes, open_window, desktop, state_path):
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    preferences_switch(window, desktop)
    desktop.press(" ")
    wait_until(lambda: "This is gone once Horda ends: [Errno 21]" in labels(window))


def test_the_gpu_switch_counts_from_the_next_start_and_is_kept(
    boxes, open_window, desktop, code_server, state_path
):
    """Chromium takes it as a switch when Horda starts, for all the pages of the run."""
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    assert Gpu(state_path).flags() == []
    switch = preferences_switch(window, desktop, preferences.GPU)
    assert switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: not state.read(state_path).pages_use_gpu)
    desktop.press("Escape")
    preferences_closed(window)
    assert Gpu(state_path).flags() == ["--disable-gpu"]
    # The pages of this run are as they were, and work.
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    close(window)
    window = open_window()
    assert not preferences_switch(window, desktop, preferences.GPU).isChecked()


def test_says_when_it_can_not_keep_the_gpu_switch(boxes, open_window, desktop, state_path):
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    preferences_switch(window, desktop, preferences.GPU)
    desktop.press(" ")
    wait_until(lambda: "Horda can't keep this, so it changes nothing: [Errno 21]" in labels(window))


def test_a_bug_that_nothing_caught_shows_in_a_toast_one_at_a_time(boxes, open_window, monkeypatch):
    """As horda.__main__ sets it up: a bug in a slot, which PySide would only print."""
    window = open_window()
    monkeypatch.setattr(sys, "excepthook", window.bug)

    def broken() -> None:
        raise ValueError("on purpose")

    done: list[bool] = []
    QTimer.singleShot(0, broken)
    QTimer.singleShot(0, broken)
    QTimer.singleShot(100, lambda: done.append(True))
    wait_until(lambda: done)
    said = "Horda hit a bug, which its log tells in full: ValueError: on purpose"
    assert toasts(window) == [said]


def preferences_switch(
    window: Window, desktop: Desktop, title: str = preferences.ONLY_CLEAN
) -> QCheckBox:
    """Opens the preferences from Projects, with the keys, goes to their General tab, after the
    Terminal one, and puts the focus on the switch with that title there."""
    button(window, "Preferences").setFocus()
    desktop.press(" ")
    wait_until(lambda: preferences_dialog(window) is not None)
    dialog = preferences_dialog(window)
    assert dialog is not None
    wait_until(lambda: dialog.isActiveWindow() and dialog.isAncestorOf(focus() or window))
    desktop.press("Ctrl+Tab")
    wait_until(lambda: shown_switch(window, preferences.ONLY_CLEAN) is not None)
    switch = shown_switch(window, title)
    assert switch is not None
    switch.setFocus()
    wait_until(lambda: focus() is switch)
    return switch


def shown_switch(window: Window, title: str) -> QCheckBox | None:
    """The switch with that title in the open preferences, if it shows."""
    dialog = preferences_dialog(window)
    shown = widgets(dialog) if dialog is not None else iter(())
    return next((w for w in shown if isinstance(w, QCheckBox) and w.text() == title), None)
