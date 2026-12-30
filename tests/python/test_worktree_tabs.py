"""Worktrees in the whole window: W in Alt+T's menu, which opens one or makes it, and D, which
deletes it with its tabs. See D_worktrees."""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QLabel

from horda.ui.window import Window
from horda.ui.worktree_dialogs import DeleteWorktree, PickWorktree
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import commit, git
from tests.support.window import (
    bands,
    button,
    buttons,
    close,
    focus,
    has_keys,
    labels,
    loaded,
    menu,
    new_terminal,
    open_folder,
    open_menu,
    open_tabs,
    page,
    prompted,
    rows,
    tab_order,
    takes_keys,
    terminal,
    toasts,
    widgets,
)

FIX = "/home/work/shop/.claude/worktrees/fix:"
"""The title of its code-server's page."""


@pytest.fixture
def vm(hosts, code_server) -> Path:
    """web, with the repository `work/shop` and the folder `work/api`."""
    vm = hosts.vm("tower", "web", "work/api/.git")
    hosts.repository(vm, "work/shop")
    code_server(vm)
    return vm


def dialog(window: Window) -> PickWorktree | DeleteWorktree | None:
    shown = (w for w in widgets(window) if isinstance(w, PickWorktree | DeleteWorktree))
    return next(shown, None)


def lines(window: Window) -> list[str]:
    """What W's dialog lists."""
    shown = dialog(window)
    return shown.lines() if isinstance(shown, PickWorktree) else []


def cut_off(window: Window) -> list[str]:
    """The texts of the dialog that have less room than they need, if any."""
    shown = dialog(window)
    assert shown is not None
    texts = (w for w in widgets(shown) if isinstance(w, QLabel) and w.wordWrap())
    return [w.text() for w in texts if w.height() < w.heightForWidth(w.width())]


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))


def ask(window: Window, desktop: Desktop, key: str) -> None:
    """Alt+T and then W or D, and waits until its dialog has the keys."""
    open_menu(window, desktop)
    desktop.press(key)

    def there() -> bool:
        shown, focused = dialog(window), focus()
        return shown is not None and focused is not None and shown.isAncestorOf(focused)

    wait_until(there, 10, lambda: (menu(window), has_keys(window), labels(window)))


def closed(window: Window) -> None:
    wait_until(lambda: dialog(window) is None and has_keys(window))


def make_fix(window: Window, desktop: Desktop) -> None:
    ask(window, desktop, "w")
    desktop.type("fix")
    desktop.press("Enter")
    wait_until(lambda: page(window) == FIX, 10, lambda: labels(window))
    wait_until(lambda: loaded(window) and has_keys(window))


def offered(window: Window) -> None:
    """Waits for the question that comes by itself once a worktree's last tab closed."""

    def there() -> bool:
        shown, focused = dialog(window), focus()
        return shown is not None and focused is not None and shown.isAncestorOf(focused)

    wait_until(there, 10, lambda: (tab_order(window), labels(window)))


def asks_nothing(window: Window) -> None:
    """Waits until no such question is there, nor one that waits hidden for the VM's answer."""
    wait_until(lambda: not window.findChildren(DeleteWorktree), 10, lambda: labels(window))


def test_w_makes_a_worktree_and_opens_it_right_after_its_project(vm, open_window, desktop):
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and loaded(window))
    ask(window, desktop, "w")
    wait_until(lambda: "Open a worktree of shop" in labels(window))
    assert lines(window) == []
    desktop.type("fix")
    wait_until(lambda: lines(window) == ["[New worktree fix]"])
    assert button(window, "Make").isEnabled()
    desktop.press("Enter")
    wait_until(lambda: page(window) == FIX, 10, lambda: labels(window))
    closed(window)
    wait_until(lambda: bands(window) == ["shop | IDE", "shop/fix | [IDE]", "api | IDE"])
    there = vm / "home/work/shop/.claude/worktrees/fix"
    assert git(there, "branch", "--show-current").strip() == "worktree-fix"
    # A terminal from there is in the worktree, and in its group.
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.type("pwd -P")
    desktop.press("Enter")
    wait_until(lambda: "worktrees/fix" in terminal(window).replace("\n", ""))
    assert tab_order(window) == ["Projects", "shop", "fix", "[>_ fix]", "api"]
    # Projects can't find it, as its folder is hidden, but it is in Recent.
    desktop.press("Alt+0")
    wait_until(lambda: "fix" in rows(window))


def test_w_lists_the_worktrees_that_are_there_whoever_made_them(vm, open_window, desktop):
    shop = vm / "home/work/shop"
    for name in ("fix", "fixes", "api"):
        git(shop, "worktree", "add", "-q", "-b", f"worktree-{name}", f".claude/worktrees/{name}")
    git(shop / ".claude/worktrees/api", "checkout", "-q", "-b", "other")
    window = open_window()
    open_shop(window, desktop)
    ask(window, desktop, "w")
    wait_until(lambda: lines(window) == ["[api · other]", "fix", "fixes"])
    assert button(window, "Open").isEnabled()
    desktop.type("fixe")
    wait_until(lambda: lines(window) == ["[fixes]", "New worktree fixe"])
    desktop.press("Down")
    wait_until(lambda: lines(window) == ["fixes", "[New worktree fixe]"])
    # The very name comes first, and then there is none to make.
    desktop.press("Backspace")
    wait_until(lambda: lines(window) == ["[fix]", "fixes"])
    desktop.type("/")
    wait_until(lambda: "has no / in it" in labels(window))
    assert lines(window) == []
    desktop.press("Backspace")
    wait_until(lambda: lines(window) == ["[fix]", "fixes"])
    assert "has no / in it" not in labels(window)
    desktop.press("Enter")
    wait_until(lambda: page(window) == FIX)
    # It is open already: from its own tab, the same project's are listed.
    closed(window)
    ask(window, desktop, "w")
    wait_until(lambda: lines(window) == ["[api · other]", "fix", "fixes"])
    desktop.press("Escape")
    closed(window)
    assert tab_order(window) == ["Projects", "shop", "[fix]"]


def test_enter_counts_also_before_the_vm_has_answered(vm, open_window, desktop):
    window = open_window()
    open_shop(window, desktop)
    (vm / "slow").touch()
    ask(window, desktop, "w")
    desktop.type("fix")
    desktop.press("Enter")
    assert lines(window) == []
    wait_until(lambda: page(window) == FIX, 10, lambda: labels(window))


def test_w_says_what_git_refuses(vm, open_window, desktop):
    window = open_window()
    open_shop(window, desktop)
    ask(window, desktop, "w")
    desktop.type("a b")
    wait_until(lambda: lines(window) == ["[New worktree a b]"])
    desktop.press("Enter")
    wait_until(lambda: "is not a valid branch name" in labels(window), 10)
    wait_until(lambda: not cut_off(window), instead=lambda: cut_off(window))
    # It can be put right at once.
    desktop.press("Backspace")
    desktop.press("Backspace")
    wait_until(lambda: lines(window) == ["[New worktree a]"])
    assert "valid branch name" not in labels(window)
    desktop.press("Escape")
    closed(window)
    # A folder that is no repository.
    desktop.press("Alt+Home")
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:" and loaded(window))
    ask(window, desktop, "w")
    wait_until(lambda: "not a git repository" in labels(window))
    assert not button(window, "Open").isEnabled()


def test_d_deletes_the_worktree_with_all_its_tabs_once_confirmed(vm, hosts, open_window, desktop):
    shop = vm / "home/work/shop"
    window = open_window()
    open_shop(window, desktop)
    open_menu(window, desktop)
    assert "Delete Worktree… D (greyed)" in menu(window)
    desktop.press("Escape")
    wait_until(lambda: not menu(window) and has_keys(window))
    make_fix(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.type("sleep 600")
    desktop.press("Enter")
    wait_until(lambda: "sleep" in hosts.tmux_in(vm, "list-panes", "-F", "#{pane_current_command}"))
    ask(window, desktop, "d")
    wait_until(lambda: "Still running: sleep" in labels(window), 10, lambda: labels(window))
    said = labels(window)
    assert "Delete the worktree fix of shop?" in said
    assert "Its 2 tabs close. ~/work/shop/.claude/worktrees/fix goes" in said
    assert "Lost" not in said and "stays" not in said
    # Enter deletes nothing.
    desktop.press("Enter")
    closed(window)
    assert tab_order(window) == ["Projects", "shop", "fix", "[>_ fix]"]
    ask(window, desktop, "d")
    wait_until(lambda: button(window, "Delete").isEnabled(), 10)
    assert buttons(window) == ["!Delete!", "Cancel"]
    button(window, "Delete").click()
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    wait_until(lambda: not (shop / ".claude/worktrees/fix").exists())
    wait_until(lambda: "worktree-fix" not in git(shop, "branch"))
    assert hosts.tmux_in(vm, "list-sessions") == ""
    assert not any("worktree" in said for said in toasts(window))
    desktop.press("Alt+0")
    wait_until(lambda: "shop" in rows(window))
    assert "fix" not in rows(window)


def test_d_says_what_is_lost_and_keeps_a_branch_that_is_not_merged(vm, open_window, desktop):
    there = vm / "home/work/shop/.claude/worktrees/fix"
    window = open_window()
    open_shop(window, desktop)
    make_fix(window, desktop)
    (there / "basket.py").write_text("")
    commit(there, "a basket")
    (there / "shop.py").write_text("changed\n")
    (there / "new.py").write_text("")
    ask(window, desktop, "d")
    lost = "Lost: 2 files that aren't committed: shop.py, new.py"
    wait_until(lambda: lost in labels(window), 10, lambda: labels(window))
    assert "The branch worktree-fix stays, with 1 commit that no other has." in labels(window)
    wait_until(lambda: not cut_off(window), instead=lambda: cut_off(window))
    button(window, "Delete").click()
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    wait_until(lambda: any("Its branch worktree-fix stays" in said for said in toasts(window)), 10)
    assert not there.exists()
    # The same name takes the branch up again, with its commit, but not what wasn't committed.
    wait_until(lambda: has_keys(window))
    make_fix(window, desktop)
    assert (there / "basket.py").exists() and not (there / "new.py").exists()


def test_d_leaves_a_locked_worktree_and_closes_the_tabs_of_one_that_is_gone(
    vm, open_window, desktop
):
    shop = vm / "home/work/shop"
    window = open_window()
    open_shop(window, desktop)
    make_fix(window, desktop)
    git(shop, "worktree", "lock", "--reason", "an agent's", ".claude/worktrees/fix")
    ask(window, desktop, "d")
    wait_until(lambda: "It is locked: an agent's." in labels(window), 10)
    assert not button(window, "Delete").isEnabled()
    assert buttons(window) == ["Delete", "Cancel"]
    desktop.press("Escape")
    closed(window)
    # Deleted elsewhere, its tabs stay until D, or Close Project.
    git(shop, "worktree", "unlock", ".claude/worktrees/fix")
    git(shop, "worktree", "remove", ".claude/worktrees/fix")
    ask(window, desktop, "d")
    wait_until(lambda: "is gone already" in labels(window), 10)
    button(window, "Close its tabs").click()
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    wait_until(lambda: "worktree-fix" not in git(shop, "branch"))


def test_closing_the_last_tab_offers_to_delete_the_worktree(vm, open_window, desktop):
    shop = vm / "home/work/shop"
    there = shop / ".claude/worktrees/fix"
    window = open_window()
    open_shop(window, desktop)
    make_fix(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    # Not while it has another tab.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[fix]"])
    asks_nothing(window)
    (there / "basket.py").write_text("")
    commit(there, "a basket")
    desktop.press("Ctrl+Alt+w")
    offered(window)
    assert tab_order(window) == ["Projects", "[shop]"]
    said = labels(window)
    assert "Delete the worktree fix of shop?" in said and "Its last tab is closed." in said
    assert "Not merged into master: 1 commit." in said
    assert "The branch worktree-fix stays, with 1 commit that no other has." in said
    # Enter keeps it.
    assert focus() is button(window, "Keep")
    desktop.press("Enter")
    closed(window)
    assert there.exists()
    # Merged, it says so, and goes with its branch; also when a shell's end closed the last tab.
    git(shop, "merge", "-q", "worktree-fix")
    make_fix(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == FIX and has_keys(window))
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ fix]"])
    wait_until(lambda: has_keys(window))
    desktop.type("exit")
    desktop.press("Enter")
    offered(window)
    assert "Everything else in it is committed, and merged into master." in labels(window)
    assert "stays" not in labels(window)
    button(window, "Delete").click()
    wait_until(lambda: not there.exists())
    wait_until(lambda: "worktree-fix" not in git(shop, "branch"))
    assert tab_order(window) == ["Projects", "[shop]"]


def test_closing_the_last_tab_asks_nothing_of_a_worktree_that_is_locked_or_gone(
    vm, open_window, desktop
):
    shop = vm / "home/work/shop"
    window = open_window()
    open_shop(window, desktop)
    make_fix(window, desktop)
    git(shop, "worktree", "lock", ".claude/worktrees/fix")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    asks_nothing(window)
    make_fix(window, desktop)
    git(shop, "worktree", "unlock", ".claude/worktrees/fix")
    git(shop, "worktree", "remove", ".claude/worktrees/fix")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    asks_nothing(window)
    assert toasts(window) == []


def test_a_worktrees_terminals_are_in_its_group_again_once_horda_starts_again(
    vm, open_window, desktop
):
    window = open_window()
    open_shop(window, desktop)
    make_fix(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    close(window)
    window = open_window()
    wait_until(lambda: bands(window) == ["shop/fix | IDE >_ fix"], 10, lambda: bands(window))
