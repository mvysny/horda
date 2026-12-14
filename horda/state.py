"""What Horda remembers between two runs: the boxes the user added, each VM's port and colour."""

import json
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from horda import boxes
from horda.boxes import Box

COLOUR = re.compile(r"#[0-9a-f]{6}")


class StateError(Exception):
    """The file is there but unusable. The message is written for the user."""


@dataclass(frozen=True)
class _Saved:
    boxes: list[Box]
    ports: dict[str, int]
    colours: dict[str, str | None]


def load(path: Path) -> list[Box]:
    """Reads the boxes, in the order they were added; none if nothing was saved yet."""
    return _read(path).boxes


def ports(path: Path) -> dict[str, int]:
    """The port on this computer that each VM got, by the VM's id."""
    return _read(path).ports


def colours(path: Path) -> dict[str, str | None]:
    """The colour of each VM's tabs, by the VM's id: `#rrggbb`, or None if the user wants none."""
    return _read(path).colours


def save(path: Path, added: list[Box]) -> None:
    """Replaces the boxes; the rest stays."""
    _write(path, replace(_read(path), boxes=added))


def save_ports(path: Path, given: dict[str, int]) -> None:
    """Replaces the ports; the rest stays."""
    _write(path, replace(_read(path), ports=given))


def save_colours(path: Path, given: dict[str, str | None]) -> None:
    """Replaces the colours; the rest stays."""
    _write(path, replace(_read(path), colours=given))


def _read(path: Path) -> _Saved:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        added = [boxes.at(host) for host in saved["boxes"]]
        # The first versions had none of these.
        given, painted = saved.get("ports", {}), saved.get("colours", {})
        if not all(isinstance(vm, str) and type(port) is int for vm, port in given.items()):
            raise ValueError("a port is no number")
        for vm, colour in painted.items():
            if not isinstance(vm, str) or not (colour is None or COLOUR.fullmatch(colour)):
                raise ValueError("a colour is not #rrggbb")
    except FileNotFoundError:
        return _Saved([], {}, {})
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(f"Can't read {path}: {e!r}") from e
    return _Saved(added, dict(given), dict(painted))


def _write(path: Path, saved: _Saved) -> None:
    """Replaces the file in one step, so a crash leaves the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    hosts = [box.host for box in saved.boxes]
    text = {"boxes": hosts, "ports": saved.ports, "colours": saved.colours}
    new.write_text(json.dumps(text, indent=2), encoding="utf-8")
    os.replace(new, path)
