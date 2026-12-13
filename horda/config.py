"""Which VMs there are, read from the user's config.toml."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    """The config is missing or wrong. The message is written for the user."""


@dataclass(frozen=True)
class VM:
    """A virtual machine with projects in it."""

    name: str
    ssh: str
    """What to call it on ssh's command line: a Host from ~/.ssh/config, or user@address."""


def load(path: Path) -> list[VM]:
    """Reads the VMs, in the order the file has them.

    Raises ConfigError if the file is missing, isn't TOML, or names no usable VM.
    """
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"There is no {path} yet.") from None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"Can't read {path}: {e}") from e
    tables = config.get("vm")
    if not isinstance(tables, list) or not tables:
        raise ConfigError(f"{path} lists no VMs.")
    return [_vm(table, path) for table in tables]


def _vm(table: object, path: Path) -> VM:
    name = table.get("name") if isinstance(table, dict) else None
    if not isinstance(table, dict) or not isinstance(name, str) or not name:
        raise ConfigError(f"{path} has a VM without a name: {table}")
    ssh = table.get("ssh", name)
    if not isinstance(ssh, str) or not ssh:
        raise ConfigError(f"{path}: the ssh of {name} has to be a text, not {ssh!r}")
    return VM(name, ssh)
