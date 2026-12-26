"""The Orca in a VM: whether it is there, where its server listens, and the link that pairs Horda's
page with it. See D_orca and R_orca_serve."""

import ipaddress
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from horda import ssh, state
from horda.code_server import app_port, can_listen
from horda.hosts import VM
from horda.server import Server
from horda.way import Way

_FOUND = '"$SHELL" -l -c "command -v orca-ide" >/dev/null 2>&1'

FIND_COMMAND = f"if {_FOUND}; then echo found; fi"
"""A `sh` command that prints `found` if the VM's login shell finds Orca, as for lazygit."""


def parse_found(output: bytes) -> bool:
    """Whether `FIND_COMMAND` found it. The login shell's own files may print something before."""
    return b"found" in output.splitlines()


_RUNTIME = "~/.config/orca/orca-runtime.json"
"""What a running Orca writes of itself, a token too, so only its address is taken from it. One that
lost its power leaves it behind: whether it answers is what counts."""

_WHERE_COMMAND = ssh.in_sh(
    "; ".join(
        [
            f"{_FOUND} || {{ echo missing; exit 0; }}",
            'echo "service $(systemctl --user is-active orca-serve 2>/dev/null)"',
            f'at=$(grep -oE "ws://[][0-9a-f.:]+" {_RUNTIME} 2>/dev/null | head -n 1)',
            '[ -n "$at" ] || exit 0',
            'said=$(curl -s -m 5 --noproxy "*" -o /dev/null -w "%{http_code}"'
            ' "http://localhost:${at##*:}/")',
            'echo "server $at $said"',
        ]
    )
)

PORT = 6768
"""Orca's own, unless it is told another."""

_LINK = re.compile(r"pairing=[A-Za-z0-9%._~-]+")
_MOST_LINK = 65536


def setup_command(port: int = PORT) -> str:
    """For the user, in a terminal of the VM: with it, Orca runs as a service that only the VM
    itself reaches, also if it was set up otherwise before."""
    return f"orca-ide serve service install --port {port} --bind 127.0.0.1"


@dataclass(frozen=True)
class Where:
    """Where a VM's Orca listens. Checked, because it comes from the VM."""

    host: str
    port: int
    exposed: str | None
    """The address it listens on, if other machines may reach that, such as 0.0.0.0; else None."""


def parse_where(output: bytes) -> Where:
    """Reads what the VM said of its Orca. Raises ValueError, with a message for the user, if there
    is none to get to, or not yet."""
    lines = output.decode(errors="replace").splitlines()
    said = {word: rest for word, _, rest in (line.partition(" ") for line in lines)}
    if "missing" in said:
        raise ValueError(
            "it has no orca-ide where its login shell looks. How to install it: "
            "https://mvysny.github.io/horda/orca/"
        )
    at, _, status = said.get("server", "").rpartition(" ")
    if status in ("", "000"):  # curl's for no answer
        if said.get("service") in ("active", "activating"):
            raise ValueError("Orca is starting, which may take half a minute")
        raise ValueError(f"Orca doesn't run. To start it, in a terminal there:\n{setup_command()}")
    if status == "404":
        raise ValueError(
            "its Orca has no page, as the server alone hasn't: install Orca's .deb or .rpm"
        )
    try:
        url = urlsplit(at)
        port = url.port
        ip = ipaddress.ip_address(url.hostname or "")
        if port is None or not 0 < port < 65536:
            raise ValueError
    except ValueError:
        raise ValueError("its Orca listens at no address and port") from None
    if not (ip.is_loopback or ip.is_unspecified):
        raise ValueError(
            f"Orca listens on {ip}, and Horda reaches only the VM's own localhost."
            f" To change that, in a terminal there:\n{setup_command(port)}"
        )
    return Where("localhost", port, None if ip.is_loopback else str(ip))


def advice_for(vm: VM, where: Where) -> str | None:
    """What the user should change if other machines may reach the VM's Orca, and how; None if they
    may not. See D_exposed_code_server."""
    if where.exposed is None:
        return None
    return (
        f"Orca in {vm.label} listens on {where.exposed}, so other VMs may reach it too. Set its"
        " address to 127.0.0.1 in a terminal there: Horda reaches it all the same.\n"
        f"{setup_command(where.port)}"
    )


def server(way: Way) -> Server[Where]:
    """The way to the VM's Orca, at the port of the client machine that an app at Orca's would get,
    see D_app_ports: the same one each time, unless another program has it."""
    return Server(
        way, _WHERE_COMMAND, parse_where, lambda where: app_port(way.vm, where.port, can_listen)
    )


def link_command(here: int) -> str:
    """A `sh` command that asks the VM's Orca for a link that pairs a page at the port `here` of
    the client machine: the page connects to the address in its link, wherever it came from."""
    return f'"$SHELL" -l -c "orca-ide pair --address 127.0.0.1:{here:d} --json"'


LINK_STATUSES = (0, 1)
"""`link_command`'s exit statuses that come with an answer; with 1 it says why there is no link."""


def parse_link(output: bytes) -> str:
    """The part of the link after its `#`, which has the secret. Raises ValueError, with a message
    for the user, if Orca gave none. The rest of the link isn't taken from the VM."""
    text = output.decode(errors="replace")
    try:
        # After whatever the login shell's own files print.
        answer = json.loads(text[text.index("{") :])
        if not answer["ok"]:
            raise ValueError(str(answer["error"]["message"]))
        result = answer["result"]
        if not result["available"]:
            raise ValueError(str(result["guidance"]))
        link = result["webClientUrl"]
    except (json.JSONDecodeError, KeyError, TypeError, RecursionError):
        raise ValueError("Orca's answer isn't one that Horda knows") from None
    except ValueError as e:
        if "{" not in text:
            raise ValueError("Orca said nothing") from None
        raise e
    if link is None:
        raise ValueError("this Orca has no page: install its .deb or .rpm")
    fragment = str(link).partition("#")[2]
    if len(fragment) > _MOST_LINK or not _LINK.fullmatch(fragment):
        raise ValueError("Orca's link isn't one that Horda knows")
    return fragment


_ED25519_SINCE = 137
"""The first Chromium with Ed25519 in WebCrypto."""


def stays_paired(chromium: str) -> bool:
    """Whether a page that a link paired is still paired once it is opened again, in the Chromium of
    this version: Orca's page keeps an Ed25519 key, and without one its pairing ends with it. See
    R_orca_serve."""
    return int(chromium.partition(".")[0]) >= _ED25519_SINCE


class Pairing:
    """At which port of the client machine the VM's page was paired with its Orca, kept in the file
    at `state_path`: the page keeps its key under its address, and the port is part of that. Whether
    Orca still lets it in, only the page knows."""

    def __init__(self, vm: VM, state_path: Path) -> None:
        self._vm = vm
        self._state_path = state_path

    def at(self, port: int) -> bool:
        """Raises StateError if the file is unusable."""
        return state.read(self._state_path).orca_pages.get(self._vm.id) == port

    def keep(self, port: int) -> None:
        """Raises StateError or OSError if it can't be kept: then the page is paired anew the next
        time, which works too."""
        state.update(
            self._state_path,
            lambda saved: replace(saved, orca_pages={**saved.orca_pages, self._vm.id: port}),
        )
