"""What Horda remembers between two runs: the boxes the user added."""

import json
import os
from pathlib import Path

from horda import boxes
from horda.boxes import Box


class StateError(Exception):
    """The file is there but unusable. The message is written for the user."""


def load(path: Path) -> list[Box]:
    """Reads the boxes, in the order they were added; none if nothing was saved yet."""
    try:
        return [boxes.at(host) for host in json.loads(path.read_text(encoding="utf-8"))["boxes"]]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(f"Can't read {path}: {e!r}") from e


def save(path: Path, added: list[Box]) -> None:
    """Replaces the file in one step, so a crash leaves the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps({"boxes": [box.host for box in added]}, indent=2), encoding="utf-8")
    os.replace(new, path)
