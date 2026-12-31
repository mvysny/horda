"""What Horda remembers between two runs, in one JSON file: `Saved`. Read it whole with `read`, and
change a part of it with `update`, which keeps the rest."""

import json
import logging
import math
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from horda import hosts
from horda.hosts import VmHost
from horda.recent import Opened

COLOUR = re.compile(r"#[0-9a-f]{6}")


class StateError(Exception):
    """The file is there but unusable. The message is written for the user."""


@dataclass(frozen=True)
class Saved:
    """What the file keeps, each under its field's name; what a file of the first versions lacks
    is as the defaults say."""

    hosts: list[VmHost] = field(default_factory=list)
    """The hosts the user added, in the order they were added."""
    ports: dict[str, int] = field(default_factory=dict)
    """The port on the client machine that each VM got, by the VM's id."""
    orca_pages: dict[str, int] = field(default_factory=dict)
    """The port on the client machine at which the page of each VM's Orca was paired, by the VM's
    id, see horda.orca.Pairing."""
    colours: dict[str, str | None] = field(default_factory=dict)
    """The colour of each VM's tabs, by the VM's id: `#rrggbb`, or None if the user wants none."""
    zoom: float = 1.0
    """How far every page is zoomed, 1 for 100 %."""
    theme: str | None = None
    """The id of the theme the user picked for the terminals, see horda.themes; None until then."""
    font: str | None = None
    """The font the user picked for the terminals, as Pango describes it, such as
    `DejaVu Sans Mono 11`; None until then."""
    recent: list[Opened] = field(default_factory=list)
    """The folders opened last, see horda.recent."""
    files_here: str | None = None
    """The folder of the client machine that a Files tab showed last, as os.fsdecode() has it; None
    until then."""
    first_tab: str = "ide"
    """What a project opens with, by its name, see horda.first_tab."""
    terminals_in: str = "tmux"
    """What keeps the terminals in the VMs, by its name, see horda.keeper."""
    pages_use_gpu: bool = True
    """Whether the pages are drawn with the GPU, see horda.gpu."""
    ctrl_tab_changes_tabs: bool = False
    """Whether Ctrl+Tab changes the tabs in place of Alt with the arrows, see horda.tab_keys."""
    tabs_collapsed: bool = False
    """Whether the tabs are collapsed to a strip, see horda.ui.tab_tree."""
    tabs_width: int = 250
    """How wide the tabs are while they aren't, in pixels, as the user dragged their edge."""
    notify_of_bells: bool = True
    """Whether a bell rung while Horda's window doesn't have the focus shows a desktop
    notification, see horda.notices."""
    bell_notices_critical: bool = False
    """Whether that notification is a critical one, which GNOME shows over a full-screen window,
    see horda.notices."""
    look_for_releases: bool = True
    """Whether Horda asks GitHub for its newest release, see horda.releases."""


_FLAGS = tuple(each.name for each in fields(Saved) if each.type is bool)
"""The switches, which are true or false and nothing else."""

_DEFAULTS = Saved()
"""Where a switch that the file lacks is read from. Never handed out: its lists and dicts would be
shared."""


def read(path: Path) -> Saved:
    """What the file says; the defaults if there is no file yet. Raises StateError if it is
    unusable."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        # As the file of an older Horda, 0.1 too, calls them.
        named = saved["boxes"] if "hosts" not in saved else saved["hosts"]
        added = list(dict.fromkeys(hosts.at(_name(name)) for name in named))
        # The first versions had none of these.
        given, painted = _by_id(saved.get("ports", {})), _by_id(saved.get("colours", {}))
        orca_pages = saved.get("orca_pages", {})
        level, theme, font = saved.get("zoom", 1), saved.get("theme"), saved.get("font")
        # A folder's "digit", from the Horda whose Alt and a digit went to a folder, is left out.
        recent = [Opened(_on_a_host(each["vm"]), each["path"]) for each in saved.get("recent", [])]
        opened = list(dict.fromkeys(recent))  # as two hosts may have become one
        files_here = saved.get("files_here")
        first_tab = saved.get("first_tab", _DEFAULTS.first_tab)
        terminals_in = saved.get("terminals_in", _DEFAULTS.terminals_in)
        tabs_width = saved.get("tabs_width", _DEFAULTS.tabs_width)
        # Any, as each is checked to be a bool right below.
        flags: dict[str, Any] = {name: saved.get(name, getattr(_DEFAULTS, name)) for name in _FLAGS}
        ports = [*given.items(), *orca_pages.items()]
        if not all(isinstance(vm, str) and type(port) is int for vm, port in ports):
            raise ValueError("a port is no number")
        for vm, colour in painted.items():
            if not isinstance(vm, str) or not (colour is None or COLOUR.fullmatch(colour)):
                raise ValueError("a colour is not #rrggbb")
        if type(level) not in (int, float) or not 0 < level < math.inf:
            raise ValueError("the zoom is no number above 0")
        if not (theme is None or isinstance(theme, str)):
            raise ValueError("the theme is no name")
        if not (font is None or isinstance(font, str)):
            raise ValueError("the font is no name")
        if not (files_here is None or isinstance(files_here, str)):
            raise ValueError("the folder of the files is no path")
        if not isinstance(first_tab, str):
            raise ValueError("the first tab is no name")
        if not isinstance(terminals_in, str):
            raise ValueError("what keeps the terminals is no name")
        if not all(isinstance(each.vm, str) and isinstance(each.path, str) for each in opened):
            raise ValueError("a recent folder is no VM and path")
        if type(tabs_width) is not int or tabs_width <= 0:
            raise ValueError("the tabs' width is no whole number above 0")
        for name, value in flags.items():
            if type(value) is not bool:
                raise ValueError(f"{name} is neither true nor false")
    except FileNotFoundError:
        return Saved()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(f"Can't read {path}: {e!r}") from e
    return Saved(
        hosts=added,
        ports=dict(given),
        orca_pages=dict(orca_pages),
        colours=dict(painted),
        zoom=float(level),
        theme=theme,
        font=font,
        recent=opened,
        files_here=files_here,
        first_tab=first_tab,
        terminals_in=terminals_in,
        tabs_width=tabs_width,
        **flags,
    )


def _name(name: str) -> str:
    """The name of a host. An older Horda took it as user@host, in any case; the user is always the
    Gateway's now, and the case doesn't count, see `hosts.at`."""
    return name.rpartition("@")[2].lower()


def _on_a_host(vm: str) -> str:
    """The id of a VM, see `VM.id`. An older Horda's client machine was no host, and its VMs' ids
    had none; see `_name` for the others."""
    uuid, _, name = vm.partition("@")
    return f"{uuid}@{_name(name) or 'localhost'}"


def _by_id(by_vm: dict[str, Any]) -> dict[str, Any]:
    return {_on_a_host(vm): value for vm, value in by_vm.items()}


def rename_older(folder: Path) -> None:
    """Gives what an older Horda kept in this folder for a VM, by its id then, the id of now. What
    is there under that already stays, and the older is left alone."""
    if not folder.is_dir():
        return
    for each in list(folder.iterdir()):
        now = folder / _on_a_host(each.name)
        if not now.exists():
            try:
                each.rename(now)
            except OSError as e:
                logging.getLogger(__name__).warning("%s stays under its old name: %s", each, e)


def update(path: Path, change: Callable[[Saved], Saved]) -> None:
    """Saves what `change` makes of what the file says now, such as
    `lambda saved: replace(saved, zoom=1.2)`: the rest stays. Raises StateError if the file is
    unusable, OSError if it can't be written."""
    _write(path, change(read(path)))


def _write(path: Path, saved: Saved) -> None:
    """Replaces the file in one step, so a crash leaves the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    text = {each.name: getattr(saved, each.name) for each in fields(saved)}
    text["hosts"] = [host.name for host in saved.hosts]
    text["recent"] = [{"vm": each.vm, "path": each.path} for each in saved.recent]
    new.write_text(json.dumps(text, indent=2), encoding="utf-8")
    os.replace(new, path)
