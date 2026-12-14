"""What Horda remembers between two runs: the boxes the user added, and the port of each VM."""

import json
import os
from pathlib import Path

from horda import boxes
from horda.boxes import Box


class StateError(Exception):
    """The file is there but unusable. The message is written for the user."""


def load(path: Path) -> list[Box]:
    """Reads the boxes, in the order they were added; none if nothing was saved yet."""
    return _read(path)[0]


def ports(path: Path) -> dict[str, int]:
    """The port on this computer that each VM got, by the VM's id."""
    return _read(path)[1]


def save(path: Path, added: list[Box]) -> None:
    """Replaces the boxes; the ports stay."""
    _write(path, added, ports(path))


def save_ports(path: Path, given: dict[str, int]) -> None:
    """Replaces the ports; the boxes stay."""
    _write(path, load(path), given)


def _read(path: Path) -> tuple[list[Box], dict[str, int]]:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        added = [boxes.at(host) for host in saved["boxes"]]
        given = saved.get("ports", {})  # the first version had none
        if not all(isinstance(vm, str) and type(port) is int for vm, port in given.items()):
            raise ValueError("a port is no number")
    except FileNotFoundError:
        return [], {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(f"Can't read {path}: {e!r}") from e
    return added, dict(given)


def _write(path: Path, added: list[Box], given: dict[str, int]) -> None:
    """Replaces the file in one step, so a crash leaves the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    saved = {"boxes": [box.host for box in added], "ports": given}
    new.write_text(json.dumps(saved, indent=2), encoding="utf-8")
    os.replace(new, path)
