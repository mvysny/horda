"""The desktop entry, as GIO reads it, for a checkout wherever it is."""

from pathlib import Path

import gi

from horda.desktop_entry import CHECKOUT, entry

gi.require_version("GioUnix", "2.0")

from gi.repository import GioUnix, GLib  # noqa: E402  # isort: skip


def read(text: str) -> GioUnix.DesktopAppInfo:
    """As GNOME reads the entry. GIO refuses one whose program it can't find."""
    keys = GLib.KeyFile()
    keys.load_from_data(text, len(text.encode()), GLib.KeyFileFlags.NONE)
    return GioUnix.DesktopAppInfo.new_from_keyfile(keys)


def test_starts_and_shows_this_checkout():
    info = read(entry(CHECKOUT))
    assert GLib.shell_parse_argv(info.get_commandline())[1] == [str(CHECKOUT / "bin" / "horda")]
    assert Path(info.get_icon().get_file().get_path()) == CHECKOUT / "horda" / "ui" / "icon.svg"
    assert (CHECKOUT / "horda" / "ui" / "icon.svg").is_file()


def test_a_folder_of_any_name_stays_one_word(tmp_path):
    checkout = tmp_path / 'my "odd" $HOME `x` \\ dir'
    start = checkout / "bin" / "horda"
    start.parent.mkdir(parents=True)
    start.write_text("#!/bin/sh\n")
    start.chmod(0o755)
    info = read(entry(checkout))
    assert GLib.shell_parse_argv(info.get_commandline())[1] == [str(start)]
    assert Path(info.get_icon().get_file().get_path()) == checkout / "horda" / "ui" / "icon.svg"
