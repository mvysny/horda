"""The About dialog, in the whole window: which Horda runs."""

import os
import subprocess

from horda import about
from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until
from tests.support.window import about_dialog, button, focus, has_keys, labels_in


def open_about(window: Window, desktop: Desktop) -> list[str]:
    """Opens it from Projects with the keys, and gives its lines once the version is there."""
    button(window, "Preferences").setFocus()
    desktop.press("Tab")
    wait_until(lambda: focus() is button(window, "About"))
    desktop.press("Enter")
    wait_until(lambda: about_dialog(window) is not None)
    dialog = about_dialog(window)
    assert dialog is not None
    wait_until(lambda: dialog.isActiveWindow() and dialog.isAncestorOf(focus() or window))
    wait_until(lambda: "Version …" not in labels_in(dialog))
    return labels_in(dialog)


def test_about_names_the_commit_of_the_checkout_and_opens_the_homepage(
    hosts, open_window, desktop, monkeypatch
):
    # In CI the checkout is another user's, which git allows by a setting in the user's own home.
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "safe.directory")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "*")
    said = subprocess.run(
        [about.ROOT / "flatpak" / "version.sh"], capture_output=True, text=True, check=True
    ).stdout.strip()
    hosts.vm(
        "tower", "web", "work/shop"
    )  # with a host, the browser's stand-in has a folder to write to
    commit = subprocess.run(
        ["git", "-C", about.ROOT, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout
    window = open_window()
    lines = open_about(window, desktop)
    assert f"Version {said}" in lines
    shown = said.split("(")[1].split(",")[0].removesuffix("-dirty")
    assert len(shown) >= 7 and commit.startswith(shown)
    assert f"Runs from {about.ROOT}" in lines
    dialog = about_dialog(window)
    button(dialog, "Homepage").click()
    opened = hosts.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == f"open {about.HOMEPAGE}\n"
    desktop.press("Escape")
    wait_until(lambda: about_dialog(window) is None and has_keys(window))


def test_about_says_what_the_flatpak_was_built_from(
    hosts, open_window, desktop, monkeypatch, tmp_path
):
    built = tmp_path / "version"
    built.write_text("0.2 (1a2b3c4, 2026-12-28)\n")
    monkeypatch.setattr(about, "BUILT", built)
    lines = open_about(open_window(), desktop)
    assert "Version 0.2 (1a2b3c4, 2026-12-28)" in lines


def test_about_says_why_it_does_not_know_the_commit(hosts, open_window, desktop, monkeypatch):
    # As in a checkout without its .git: git looks nowhere else for one.
    monkeypatch.setenv("GIT_DIR", os.devnull)
    lines = open_about(open_window(), desktop)
    assert any(line.startswith("Version unknown: ") for line in lines)
