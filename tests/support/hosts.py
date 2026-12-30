"""Hosts and VMs made of folders, and the programs through which Horda takes them for real ones."""

import atexit
import getpass
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

_BIN = Path(__file__).parent / "bin"

# What the commands need. Nothing else is on the PATH: no real ssh, and no real virsh either.
_TOOLS = (  # noqa: SIM905
    "sh bash base64 cp curl env cat cut dirname echo fzf find git grep head id mkdir mktemp mv ps"
    " python3 readlink rm rmdir sed sleep tail test timeout tmux tr xargs"
).split()

HERDR_CORE = shutil.which("herdr-core")
"""The real one, where there is one: see "herdr-core" in design/testing.md."""
if HERDR_CORE is not None:
    _TOOLS.append("herdr-core")


@dataclass
class Hosts:
    """Each VM has a tmux server of its own, and a core of herdr-core's, never those of whoever runs
    the tests."""

    root: Path
    bin: Path
    tmux: Path
    """Short, as a socket's path can't be long."""
    _vms: int = 0
    _real: bool = False

    def host(self, name: str) -> Path:
        folder = self.root / name
        folder.mkdir(parents=True, exist_ok=True)
        self.gateway(name)
        return folder

    @property
    def names(self) -> list[str]:
        """The hosts so far."""
        return sorted(each.name for each in self.root.glob("*/"))

    def gateway(self, name: str) -> Path:
        """The Gateway of the host, run as sshd would, with the request in its environment: the
        dummy of tests/support/bin/gateway, or the real one once `use_the_real_gateway` was
        called."""
        folder = self.tmux / "g" / name  # short, as the real one's sockets are below it
        program = folder / "horda-gateway"
        if folder.exists():
            return program
        (folder / "state/masters").mkdir(parents=True)
        (folder / "state/id_ed25519.pub").write_text(f"ssh-ed25519 AAAA horda@{name}\n")
        if self._real:
            self._install(name)
            return program
        # Read in by this shell rather than started by it, as each request runs it.
        known = {
            "FAKE_HOSTS": self.root,
            "FAKE_HOST": name,
            "FAKE_GATEWAY_KEY": folder / "state/id_ed25519.pub",
            "FAKE_LOGIN": getpass.getuser(),
            "FAKE_SSH": _BIN / "ssh",
            "PATH": self.bin,
        }
        said = "".join(f"{name}={shlex.quote(str(value))}\n" for name, value in known.items())
        program.write_text(f"#!/bin/bash\n{said}. {shlex.quote(str(_BIN / 'gateway'))}\n")
        program.chmod(0o755)
        return program

    def use_the_real_gateway(self) -> None:
        """On all hosts, those so far too: for what the Gateway itself does, its config and its look
        at the network, and for the real ssh, whose connections to the VMs it makes. It takes ten
        times as much of the processor for each request."""
        self._real = True
        for folder in (self.tmux / "g").glob("*/"):
            self._install(folder.name)

    def _install(self, name: str) -> None:
        """Its virsh, ip and ssh are the host's stand-ins, whatever its environment says. It lets
        Horda in to a VM whose network isn't clean, as the VMs here have no filter unless a test
        gives them one; its `config.toml` is beside it."""
        # Only now, as the submodule is needed for nothing else here.
        from tests.gateway.tests.host import install

        folder = self.tmux / "g" / name
        (folder / "bin").mkdir()
        stand_ins = {
            "virsh": _BIN / "on_host/virsh",
            "ip": _BIN / "on_host/ip",
            "ssh": _BIN / "ssh",
        }
        for tool, stand_in in stand_ins.items():
            wrapper = folder / "bin" / tool
            wrapper.write_text(
                f"#!/bin/bash\nexport FAKE_HOSTS={shlex.quote(str(self.root))} FAKE_HOST={name}\n"
                f'export PATH={shlex.quote(str(self.bin))}\nexec {stand_in} "$@"\n'
            )
            wrapper.chmod(0o755)
        (folder / "config.toml").write_text(
            f'login = "{getpass.getuser()}"\nallow_unclean_network = true\n'
        )
        install(
            folder / "horda-gateway",
            config=folder / "config.toml",
            state=folder / "state",
            path=f"{folder / 'bin'}:{self.bin}:/usr/bin:/usr/sbin",
        )

    def vm(
        self,
        on: str,
        name: str,
        *folders: str,
        state: str = "running",
        lazygit: bool = False,
        claude: bool = False,
    ) -> Path:
        """`vm("tower", "web", "work/shop")` is a running VM with one project, on its host's bridge
        with no filter, as libvirt's default network has it. With `lazygit`, the stand-in for
        lazygit; with `claude`, the one for Claude Code.

        Its UUID is another in each run, as Horda picks the VM's port on the client machine by it:
        runs at the same time, such as two agents', would want the same port."""
        self._vms += 1
        vm = self.host(on) / name
        (vm / "home").mkdir(parents=True)
        for folder in folders:
            (vm / "home" / folder).mkdir(parents=True)
        (vm / "uuid").write_text(f"{uuid4()}\n")
        (vm / "state").write_text(f"{state}\n")
        (vm / "address").write_text(f"192.168.122.{self._vms}")
        tmux = self.tmux / str(self._vms)
        tmux.mkdir()  # see own_tmux
        (vm / "tmux-dir").write_text(str(tmux))
        (vm / "port").write_text(f"vnet{self._vms}")
        if lazygit:
            self.add_lazygit(vm)
        if claude:
            self.add_program(vm, "claude")
        return vm

    def filter(self, vm: Path, ips: list[str] | None = None) -> None:
        """Gives the VM's port libvirt's clean-traffic filter, with these IPs: by default its own
        address, as it is now."""
        given = [(vm / "address").read_text()] if ips is None else ips
        (vm / "filter").write_text(" ".join(given))

    def bridge_port(self, name: str, port: str) -> None:
        """Puts a port of no VM on the host's bridge, as a NIC is on a bridge to the LAN."""
        with (self.host(name) / "bridge-ports").open("a") as ports:
            ports.write(f"{port}\n")

    def add_lazygit(self, vm: Path) -> None:
        """Into the VM's ~/.local/bin, where only its login shell looks."""
        self.add_program(vm, "lazygit")

    def add_program(self, vm: Path, name: str) -> None:
        """The stand-in for a program, `lazygit` or `claude`, into the VM's ~/.local/bin, where only
        its login shell looks."""
        tools = vm / "home/.local/bin"
        tools.mkdir(parents=True, exist_ok=True)
        (tools / name).symlink_to(_BIN / name)

    def repository(self, vm: Path, folder: str) -> Path:
        """Makes the folder in the VM's home a git repository with one commit, which holds the file
        `shop.py` and ignores `.env`; and says where it is."""
        there = vm / "home" / folder
        there.mkdir(parents=True, exist_ok=True)
        (there / "shop.py").write_text("print('shop')\n")
        (there / ".gitignore").write_text(".env\n")
        git(there, "init", "-q", "-b", "master")
        commit(there, "one")
        return there

    def tmux_in(self, vm: Path, *args: str) -> str:
        """Asks the VM's tmux."""
        environment = own_tmux(Path((vm / "tmux-dir").read_text()))
        answer = subprocess.run(["tmux", *args], env=environment, capture_output=True, text=True)
        return answer.stdout

    def herdr_in(self, vm: Path, *args: str) -> str:
        """Asks the VM's herdr-core."""
        assert HERDR_CORE is not None
        environment = own_herdr(Path((vm / "tmux-dir").read_text()), vm / "home")
        answer = subprocess.run(
            [HERDR_CORE, *args], env=environment, capture_output=True, text=True, cwd=vm / "home"
        )
        return answer.stdout

    def stop(self) -> None:
        """Ends every VM's tmux and herdr-core, and with them the sessions. The folders of those
        stay until the run ends, see `_clear`: what a closed terminal still asked of a VM may come
        after this, and a tmux whose folder is gone would start the user's own server."""
        for vm in range(1, self._vms + 1):
            _end_tmux(self.tmux / str(vm))
            _end_herdr(self.tmux / str(vm))
        shutil.rmtree(self.tmux / "g", ignore_errors=True)


_made: list[Path] = []
"""The `tmux` of all the hosts of this run."""


def _end_tmux(folder: Path) -> None:
    subprocess.run(["tmux", "kill-server"], env=own_tmux(folder), capture_output=True)


def _end_herdr(folder: Path) -> None:
    """With no core in the folder, starts none: herdr-core's `stop` asks only one that listens."""
    if HERDR_CORE is not None and (folder / "herdr-core").exists():
        environment = own_herdr(folder, folder)
        subprocess.run([HERDR_CORE, "server", "stop"], env=environment, capture_output=True)


@atexit.register
def _clear() -> None:
    """Ends the tmux servers that came after their hosts' `stop`, and deletes all the folders."""
    if _made:
        time.sleep(1)  # for what the last test's VMs were still asked
    for short in _made:
        for folder in short.iterdir():
            if any(folder.glob("tmux-*/default")):
                _end_tmux(folder)
            _end_herdr(folder)
        shutil.rmtree(short, ignore_errors=True)


def git(folder: Path, *args: str) -> str:
    """What git says in the folder, without the settings of whoever runs the tests."""
    who = ["-c", "user.name=dev", "-c", "user.email=dev@example.com"]
    environment = {"PATH": os.environ["PATH"], "HOME": str(folder), "GIT_CONFIG_NOSYSTEM": "1"}
    argv = ["git", *who, *args]
    return subprocess.run(
        argv, cwd=folder, env=environment, capture_output=True, text=True, check=True
    ).stdout


def commit(folder: Path, message: str) -> None:
    """Commits all there is."""
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", message)


def tmux_passes_status() -> bool:
    """Whether the client machine's tmux passes on what a program says it does, OSC 7501, by itself,
    as from 3.9 on (R_program_status); a build of tmux's master, `next-3.9`, does too."""
    version = subprocess.run(["tmux", "-V"], capture_output=True, text=True).stdout
    found = re.search(r"(\d+)\.(\d+)", version)
    return found is None or (int(found[1]), int(found[2])) >= (3, 9)


def own_tmux(folder: Path) -> dict[str, str]:
    """An environment whose tmux is the server in `folder`, which has to be there: tmux takes a
    TMUX_TMPDIR that isn't there for none, and goes to /tmp, the user's own server, which a test's
    `kill-server` then ends. See design/testing.md."""
    assert folder.is_dir(), f"no {folder}: its tmux would be the user's own"
    # A session made so starts the VM's login shell, not the user's own from the passwd file.
    return {"PATH": os.environ["PATH"], "TMUX_TMPDIR": str(folder), "SHELL": str(_BIN / "login")}


def own_herdr(folder: Path, home: Path) -> dict[str, str]:
    """An environment whose herdr-core listens in `folder`, with its state and its config in `home`,
    and is started without systemd, as its runtime folder isn't the user's (R_herdr_core)."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "XDG_RUNTIME_DIR": str(folder),
        "SHELL": str(_BIN / "login"),
    }


def make(folder: Path, setenv: Callable[[str, str], None]) -> Hosts:
    """No hosts yet, and an environment in which Horda reaches none but those added later."""
    tools = folder / "bin"
    tools.mkdir()
    for tool in _TOOLS:
        real = shutil.which(tool)
        assert real is not None, f"the tests need {tool}"
        (tools / tool).symlink_to(real)
    (tools / "ssh").symlink_to(_BIN / "ssh")
    setenv("PATH", str(tools))
    setenv("FAKE_HOSTS", str(folder / "hosts"))
    short = Path(tempfile.mkdtemp(prefix="horda-tmux-"))
    _made.append(short)
    setenv("FAKE_GATEWAYS", str(short / "g"))
    return Hosts(folder / "hosts", tools, short)
