"""What Horda remembers between two runs: the boxes the user added, each VM's port and colour, how
far the pages are zoomed, the terminals' theme and font, the folders opened last, whether Horda
connects only to VMs whose network is clean, whether the pages are drawn with the GPU, whether
Alt with the arrows changes the tabs, and whether a bell shows a desktop notification, and a
critical one."""

import json
import math
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from horda import boxes
from horda.boxes import Box
from horda.recent import Opened

COLOUR = re.compile(r"#[0-9a-f]{6}")


class StateError(Exception):
    """The file is there but unusable. The message is written for the user."""


@dataclass(frozen=True)
class _Saved:
    boxes: list[Box]
    ports: dict[str, int]
    colours: dict[str, str | None]
    zoom: float
    theme: str | None
    font: str | None
    recent: list[Opened]
    only_clean: bool
    gpu: bool
    arrows: bool
    qtermwidget: bool
    notices: bool
    critical: bool


def load(path: Path) -> list[Box]:
    """Reads the boxes, in the order they were added; none if nothing was saved yet."""
    return _read(path).boxes


def ports(path: Path) -> dict[str, int]:
    """The port on this computer that each VM got, by the VM's id."""
    return _read(path).ports


def colours(path: Path) -> dict[str, str | None]:
    """The colour of each VM's tabs, by the VM's id: `#rrggbb`, or None if the user wants none."""
    return _read(path).colours


def zoom(path: Path) -> float:
    """How far every page is zoomed, 1 for 100 %."""
    return _read(path).zoom


def theme(path: Path) -> str | None:
    """The id of the theme the user picked for the terminals, see horda.themes; None until then."""
    return _read(path).theme


def font(path: Path) -> str | None:
    """The font the user picked for the terminals, as Pango describes it, such as
    `DejaVu Sans Mono 11`; None until then."""
    return _read(path).font


def recent(path: Path) -> list[Opened]:
    """The folders opened last, see horda.recent."""
    return _read(path).recent


def only_clean(path: Path) -> bool:
    """Whether Horda connects only to VMs whose network is clean, see horda.guard; not until the
    user says so."""
    return _read(path).only_clean


def pages_use_gpu(path: Path) -> bool:
    """Whether the pages are drawn with the GPU, see horda.gpu; until the user says otherwise."""
    return _read(path).gpu


def terminals_use_qtermwidget(path: Path) -> bool:
    """Whether qtermwidget draws the terminals, see horda.terminal_drawing; until the user says
    otherwise."""
    return _read(path).qtermwidget


def arrows_change_tabs(path: Path) -> bool:
    """Whether Alt with the arrows changes the tabs in place of Alt with the page keys, see
    horda.tab_keys; not until the user says so."""
    return _read(path).arrows


def notify_of_bells(path: Path) -> bool:
    """Whether a bell rung while Horda's window doesn't have the focus shows a desktop
    notification, see horda.notices; until the user says otherwise."""
    return _read(path).notices


def bell_notices_critical(path: Path) -> bool:
    """Whether that notification is a critical one, which GNOME shows over a full-screen window,
    see horda.notices; not until the user says so."""
    return _read(path).critical


def save(path: Path, added: list[Box]) -> None:
    """Replaces the boxes; the rest stays."""
    _write(path, replace(_read(path), boxes=added))


def save_ports(path: Path, given: dict[str, int]) -> None:
    """Replaces the ports; the rest stays."""
    _write(path, replace(_read(path), ports=given))


def save_colours(path: Path, given: dict[str, str | None]) -> None:
    """Replaces the colours; the rest stays."""
    _write(path, replace(_read(path), colours=given))


def save_zoom(path: Path, level: float) -> None:
    """Replaces the zoom; the rest stays."""
    _write(path, replace(_read(path), zoom=level))


def save_theme(path: Path, theme_id: str) -> None:
    """Replaces the terminals' theme; the rest stays."""
    _write(path, replace(_read(path), theme=theme_id))


def save_font(path: Path, description: str) -> None:
    """Replaces the terminals' font; the rest stays."""
    _write(path, replace(_read(path), font=description))


def save_recent(path: Path, given: list[Opened]) -> None:
    """Replaces the folders opened last; the rest stays."""
    _write(path, replace(_read(path), recent=given))


def save_only_clean(path: Path, on: bool) -> None:
    """Replaces whether Horda connects only to VMs whose network is clean; the rest stays."""
    _write(path, replace(_read(path), only_clean=on))


def save_pages_use_gpu(path: Path, on: bool) -> None:
    """Replaces whether the pages are drawn with the GPU; the rest stays."""
    _write(path, replace(_read(path), gpu=on))


def save_terminals_use_qtermwidget(path: Path, on: bool) -> None:
    """Replaces whether qtermwidget draws the terminals; the rest stays."""
    _write(path, replace(_read(path), qtermwidget=on))


def save_arrows_change_tabs(path: Path, on: bool) -> None:
    """Replaces whether Alt with the arrows changes the tabs; the rest stays."""
    _write(path, replace(_read(path), arrows=on))


def save_notify_of_bells(path: Path, on: bool) -> None:
    """Replaces whether a bell shows a desktop notification; the rest stays."""
    _write(path, replace(_read(path), notices=on))


def save_bell_notices_critical(path: Path, on: bool) -> None:
    """Replaces whether that notification is a critical one; the rest stays."""
    _write(path, replace(_read(path), critical=on))


def _read(path: Path) -> _Saved:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        added = [boxes.at(host) for host in saved["boxes"]]
        # The first versions had none of these.
        given, painted = saved.get("ports", {}), saved.get("colours", {})
        level, theme, font = saved.get("zoom", 1), saved.get("theme"), saved.get("font")
        # A folder's "digit", from the Horda whose Alt and a digit went to a folder, is left out.
        opened = [Opened(folder["vm"], folder["path"]) for folder in saved.get("recent", [])]
        clean = saved.get("only_clean_networks", False)
        gpu = saved.get("pages_use_gpu", True)
        arrows = saved.get("arrows_change_tabs", False)
        qtermwidget = saved.get("terminals_use_qtermwidget", True)
        notices = saved.get("notify_of_bells", True)
        critical = saved.get("bell_notices_critical", False)
        if not all(isinstance(vm, str) and type(port) is int for vm, port in given.items()):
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
        if not all(isinstance(each.vm, str) and isinstance(each.path, str) for each in opened):
            raise ValueError("a recent folder is no VM and path")
        if type(clean) is not bool:
            raise ValueError("only_clean_networks is neither true nor false")
        if type(gpu) is not bool:
            raise ValueError("pages_use_gpu is neither true nor false")
        if type(arrows) is not bool:
            raise ValueError("arrows_change_tabs is neither true nor false")
        if type(qtermwidget) is not bool:
            raise ValueError("terminals_use_qtermwidget is neither true nor false")
        if type(notices) is not bool:
            raise ValueError("notify_of_bells is neither true nor false")
        if type(critical) is not bool:
            raise ValueError("bell_notices_critical is neither true nor false")
    except FileNotFoundError:
        return _Saved([], {}, {}, 1.0, None, None, [], False, True, False, True, True, False)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(f"Can't read {path}: {e!r}") from e
    return _Saved(
        added,
        dict(given),
        dict(painted),
        float(level),
        theme,
        font,
        opened,
        clean,
        gpu,
        arrows,
        qtermwidget,
        notices,
        critical,
    )


def _write(path: Path, saved: _Saved) -> None:
    """Replaces the file in one step, so a crash leaves the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    hosts = [box.host for box in saved.boxes]
    recent = [{"vm": each.vm, "path": each.path} for each in saved.recent]
    text = {
        "boxes": hosts,
        "ports": saved.ports,
        "colours": saved.colours,
        "zoom": saved.zoom,
        "theme": saved.theme,
        "font": saved.font,
        "recent": recent,
        "only_clean_networks": saved.only_clean,
        "pages_use_gpu": saved.gpu,
        "arrows_change_tabs": saved.arrows,
        "terminals_use_qtermwidget": saved.qtermwidget,
        "notify_of_bells": saved.notices,
        "bell_notices_critical": saved.critical,
    }
    new.write_text(json.dumps(text, indent=2), encoding="utf-8")
    os.replace(new, path)
