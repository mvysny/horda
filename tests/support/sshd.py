"""Puts the real ssh between Horda and the hosts and VMs of `tests.support.hosts`.

Every host and every VM gets an sshd of its own, so each has its own key. They listen on this
computer only, run as whoever runs the tests, and let in one key that is made for them. Nobody's
~/.ssh is read or changed. ssh knows each host's key, as it has to, and no VM's.
"""

import getpass
import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

from tests.support.hosts import Hosts, own_tmux

# Not the PATH, where `ssh` is the stand-in.
_REAL = "/usr/bin:/usr/sbin"

_USER = getpass.getuser()

SFTP_SERVER = next(
    (
        path
        for path in ("/usr/libexec/openssh/sftp-server", "/usr/lib/openssh/sftp-server")
        if Path(path).exists()
    ),
    "sftp-server",
)
"""Where Fedora and Ubuntu have what sshd runs for SFTP."""

# The address that virsh reports for a VM here. To connect to it is to connect to this computer, and
# unlike 127.0.0.1, which Horda rightly refuses, it could be another machine's.
_THIS_COMPUTER = "0.0.0.0"

_SSHD = """
ListenAddress 127.0.0.1
Port {port}
HostKey {key}
AuthorizedKeysFile {authorized}
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
PidFile none
# The keys are below /tmp, where everybody may write.
StrictModes no
# A test that gets refused would be shut out for a while, and the next one with it.
PerSourcePenalties no
Banner {greeting}
SetEnv {environment}
Subsystem sftp {sftp_server}
"""

_SSH = """
IdentityFile {folder}/key
IdentitiesOnly yes
IdentityAgent none
UserKnownHostsFile {folder}/known_hosts
GlobalKnownHostsFile /dev/null
"""


class RealSsh:
    """Takes the place of the stand-in for ssh. The virsh on the hosts is still one."""

    def __init__(self, hosts: Hosts, horda: bool = False) -> None:
        """With `horda`, the hosts have a user of that name, as real ones do: for the Flatpak's own
        ssh, which nothing can stand in for."""
        self._hosts = hosts
        hosts.use_the_real_gateway()
        self._folder = hosts.root.parent / "ssh"
        self._folder.mkdir()
        self._sshds: dict[str, subprocess.Popen[bytes]] = {}
        self._ports: dict[str, int] = {}
        self._config = self._folder / "config"
        """Where each machine is."""
        self._config.write_text(_SSH.format(folder=self._folder))
        self._make_key("key")
        self._users = self._folder / "passwd" if horda else None
        """What a host has for /etc/passwd, if not this computer's: with `horda` too, who is the
        user that runs the tests, as sshd can log in nobody else here."""
        if self._users is not None:
            user = f"horda:x:{os.getuid()}:{os.getgid()}::/:/bin/sh\n"
            self._users.write_text(Path("/etc/passwd").read_text() + user)
            # Without the group tty, which bwrap's namespace doesn't have: sshd would try to give it
            # each terminal, and fail.
            groups = Path("/etc/group").read_text().splitlines(keepends=True)
            self._users.with_name("group").write_text(
                "".join(line for line in groups if not line.startswith("tty:"))
            )
        stand_in = hosts.bin / "ssh"
        stand_in.unlink()  # a link, and writing would go through it
        # It reads where the machines are, in the place of no config, and logs in the user who runs
        # the tests in the place of horda: sshd can let in nobody else here.
        stand_in.write_text(
            "#!/bin/bash\n"
            f"options=(-o UserKnownHostsFile={self._folder}/known_hosts)\n"
            "while [ $# -gt 0 ]; do\n"
            '  case "$1 $2" in\n'
            f'    "-F none") options+=(-F {self._config}); shift 2 ;;\n'
            f'    "-l horda") options+=(-l {_USER}); shift 2 ;;\n'
            '    *) options+=("$1"); shift ;;\n'
            "  esac\n"
            "done\n"
            f'exec {_real("ssh")} "${{options[@]}}"\n'
        )
        stand_in.chmod(0o755)
        (hosts.bin / "ssh-keygen").symlink_to(_real("ssh-keygen"))

    def host(self, name: str, known: bool = True) -> None:
        """Lets Horda in to a host, whose key ssh knows unless not `known`."""
        on_host = {"FAKE_HOST": name}
        # It logs in to a VM with the one key that all let in, and at the port of that VM's sshd,
        # which it finds by the UUID in the name of the connection's socket.
        gateway = self._hosts.gateway(name).parent
        for file in ("key", "key.pub"):
            shutil.copy(
                self._folder / file, gateway / "state" / file.replace("key", "id_ed25519", 1)
            )
        to_vm = gateway / "bin/ssh"
        to_vm.write_text(
            "#!/bin/bash\n"
            '[[ "$*" =~ /masters/([0-9a-f-]{36}) ]]\n'
            f'exec {_real("ssh")} -p "$(< {self._folder}/port-${{BASH_REMATCH[1]}})" "$@"\n'
        )
        environment = on_host | {"FAKE_HOSTS": os.environ["FAKE_HOSTS"]}
        key = self._listen(
            name,
            name,
            environment,
            more=f"ForceCommand {gateway / 'horda-gateway'}\n",
            users=self._users,
        )
        if known:
            self._know(name, key)

    def vm(
        self,
        vm: Path,
        home: str | None = None,
        lets_in: bool = True,
        greeting: str = "",
    ) -> None:
        """Lets Horda in to a VM, and to its host. No two VMs can have the same name.

        `greeting` is sent before the login.
        """
        host = vm.parent.name
        if host not in self._sshds:
            self.host(host)
        key_name = f"{vm.name}.{host}"
        # The VM's own tmux and herdr-core, also where the VM is this computer, with its owner's.
        tmux = own_tmux(Path((vm / "tmux-dir").read_text()))["TMUX_TMPDIR"]
        environment = {
            "HOME": home or str(vm / "home"),
            "TMUX_TMPDIR": tmux,
            "XDG_RUNTIME_DIR": tmux,
        }
        self._listen(key_name, vm.name, environment, lets_in, greeting)
        (vm / "address").write_text(_THIS_COMPUTER)
        uuid = (vm / "uuid").read_text().strip()
        (self._folder / f"port-{uuid}").write_text(str(self._ports[key_name]))

    def client(self, folder: Path, name: str) -> str:
        """Makes the folder one of a Horda that is let in to this host and accepted its key. Returns
        where that Horda reaches the host."""
        folder.mkdir(parents=True, exist_ok=True)
        for file in ("key", "key.pub"):
            shutil.copy(self._folder / file, folder / file.replace("key", "id_ed25519", 1))
        at = f"127.0.0.1:{self._ports[name]}"
        kind, blob = (self._folder / f"{name}-key.pub").read_text().split()[:2]
        with (folder / "known_hosts").open("a") as known:
            known.write(f"{at} {kind} {blob}\n")
        return at

    def know(self, name: str) -> None:
        """ssh knows the key of another machine under this name, as for a VM that was installed
        anew since."""
        key = self._make_key(f"other-{name}-key")
        self._know(name, key)

    def cut(self, key_name: str) -> None:
        """Ends every connection to a machine, as a crash of it would. It takes new ones."""
        self._signal(key_name, signal.SIGKILL)

    def freeze(self, key_name: str) -> None:
        """Every connection to a machine stops answering, as after a suspend that the network
        didn't last through, and ssh notices only when its keep-alives go unanswered. It takes new
        ones."""
        self._signal(key_name, signal.SIGSTOP)

    def end_reports(self, name: str) -> None:
        """Kills the Gateway that reports, as the host does when it is out of memory: it says
        nothing more, and ssh keeps the connection for whoever uses it."""
        for pid in below(self._sshds[name].pid):
            try:
                asked = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
                if b"SSH_ORIGINAL_COMMAND=report" in asked:
                    os.kill(pid, signal.SIGKILL)
            except (FileNotFoundError, ProcessLookupError):
                continue  # it ended since, as the programs that a report runs do all the time

    def logins(self, key_name: str) -> int:
        """How many times ssh logged in to a machine."""
        return (self._folder / f"{key_name}-log").read_text().count("Accepted publickey")

    def _signal(self, key_name: str, number: signal.Signals) -> None:
        for pid in below(self._sshds[key_name].pid):
            try:
                os.kill(pid, number)
            except ProcessLookupError:
                continue  # it ended with the one before it

    def stop(self) -> None:
        for key_name, sshd in self._sshds.items():
            self.cut(key_name)
            sshd.terminate()
            sshd.wait()

    def _listen(
        self,
        key_name: str,
        name: str,
        environment: dict[str, str],
        lets_in: bool = True,
        greeting: str = "",
        more: str = "",
        users: Path | None = None,
    ) -> Path:
        """Starts an sshd for a machine, which ssh reaches as `name` and keeps the key of as
        `key_name`; returns that key."""
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        key = self._make_key(f"{key_name}-key")
        banner = self._folder / f"{key_name}-greeting"
        banner.write_text(greeting)
        config = self._folder / f"{key_name}-sshd"
        config.write_text(
            _SSHD.format(
                port=port,
                key=key,
                authorized=self._folder / "key.pub" if lets_in else "none",
                greeting=banner if greeting else "none",
                sftp_server=SFTP_SERVER,
                environment=" ".join(f'"{name}={value}"' for name, value in environment.items()),
            )
            + more
        )
        with self._config.open("a") as ssh_config:
            ssh_config.write(f"Host {name}\n  HostName 127.0.0.1\n  Port {port}\n")
            ssh_config.write(f"  HostKeyAlias {key_name}\n")

        log = self._folder / f"{key_name}-log"
        command: list[str | Path] = [_real("sshd"), "-D", "-e", "-f", config]
        if users is not None:
            seen: list[str | Path] = ["--dev-bind", "/", "/", "--ro-bind", users, "/etc/passwd"]
            seen += ["--ro-bind", users.with_name("group"), "/etc/group"]
            command = [_real("bwrap"), "--die-with-parent", *seen, *command]
        with log.open("wb") as stderr:
            sshd = subprocess.Popen(command, stderr=stderr)
        self._sshds[key_name] = sshd
        self._ports[key_name] = port
        deadline = time.monotonic() + 10
        while "Server listening" not in (said := log.read_text()):
            assert sshd.poll() is None and time.monotonic() < deadline, f"no sshd:\n{said}"
            time.sleep(0.01)
        return key

    def _know(self, name: str, key: Path) -> None:
        """Hashed, as ssh writes names on Debian and Ubuntu."""
        known_hosts = self._folder / "known_hosts"
        with known_hosts.open("a") as known:
            known.write(f"{name} {Path(f'{key}.pub').read_text()}")
        subprocess.run([_real("ssh-keygen"), "-q", "-H", "-f", known_hosts], check=True)

    def _make_key(self, name: str) -> Path:
        key = self._folder / name
        command = [_real("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", key]
        subprocess.run(command, check=True)
        return key


def _real(program: str) -> str:
    path = shutil.which(program, path=_REAL)
    assert path is not None, f"the tests need {program}"
    return path


def below(pid: int) -> list[int]:
    """The processes that a process started, and those that they started."""
    try:
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    except (FileNotFoundError, ProcessLookupError):
        return []
    return [each for child in map(int, children) for each in (child, *below(child))]
