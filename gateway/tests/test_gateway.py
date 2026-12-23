"""The Gateway as sshd runs it: a program with the request in its environment. The VM is a real sshd
on this computer; only `virsh` and `ip` are stand-ins, and `ssh` is told that sshd's port. What
sshd's own file and `setup` do takes root, and is tried on `bin/vms`' `gateway`."""

import getpass
import json
import os
import pty
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).parent
WEB = "11111111-2222-3333-4444-555555555555"
PHONE = "66666666-7777-8888-9999-000000000000"
NOBODY = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

# To connect to it is to connect to this computer, and unlike 127.0.0.1, which the Gateway rightly
# doesn't take from a lease, it could be another machine's.
HERE_TOO = "0.0.0.0"

SSHD = """
ListenAddress 127.0.0.1
Port {port}
HostKey {folder}/hostkey
AuthorizedKeysFile {folder}/authorized
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
PidFile none
StrictModes no
PerSourcePenalties no
LogLevel VERBOSE
"""


def _domain(bridge: str | None, port: str) -> str:
    source = "<source network='default'/>" if bridge is None else f"<source bridge='{bridge}'/>"
    interface = f"<interface>{source}<target dev='{port}'/></interface>"
    return f"<domain><devices>{interface}</devices></domain>"


def _binding(owner: str, ip: str | None, name: str = "clean-traffic") -> str:
    parameter = "" if ip is None else f"<parameter name='IP' value='{ip}'/>"
    return (
        f"<filterbinding><owner><name>{owner}</name></owner>"
        f"<filterref filter='{name}'>{parameter}</filterref></filterbinding>"
    )


class Box:
    """A box with the VMs `web`, which runs and is this computer's sshd, and `phone`, also on."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.bin = folder / "bin"
        self.state = folder / "state"
        self.config = folder / "config.toml"
        (self.state / "masters").mkdir(parents=True)
        self.bin.mkdir()
        shutil.copy(HERE / "bin" / "virsh", self.bin)
        self.vms = {
            uuid: {
                "name": name,
                "state": "running",
                "port": port,
                "xml": _domain("virbr0", port),
                "lease": lease,
            }
            for uuid, name, port, lease in (
                (WEB, "web", "vnet0", HERE_TOO),
                (PHONE, "phone", "vnet1", "127.0.0.9"),
            )
        }
        self.bindings = {
            "vnet0": _binding("web", HERE_TOO),
            "vnet1": _binding("phone", "127.0.0.9"),
        }
        self.links = [
            {"ifname": "virbr0"},
            {"ifname": "vnet0", "master": "virbr0"},
            {"ifname": "vnet1", "master": "virbr0"},
        ]
        self.broken = self.stuck = ""
        self.config.write_text(f'login = "{getpass.getuser()}"\n')
        text = (HERE.parent / "horda-gateway").read_text()
        for name, value in (
            ("CONFIG", self.config),
            ("STATE", self.state),
            ("PATH", f"{self.bin}:/usr/bin:/usr/sbin"),
        ):
            start = text.index(f"\n{name} = ") + 1
            text = f'{text[:start]}{name} = "{value}"{text[text.index(chr(10), start) :]}'
        self.program = folder / "horda-gateway"
        self.program.write_text(text)
        self.program.chmod(0o755)
        self._start_sshd()
        self.save()

    def _start_sshd(self) -> None:
        for name in ("hostkey", "state/id_ed25519"):
            key = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.folder / name)]
            subprocess.run(key, check=True)
        shutil.copy(self.state / "id_ed25519.pub", self.folder / "authorized")
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        (self.folder / "sshd_config").write_text(SSHD.format(port=port, folder=self.folder))
        ssh = self.bin / "ssh"
        ssh.write_text(
            f'#!/bin/sh\necho "$@" >> {self.bin}/ssh-asked\nexec /usr/bin/ssh -p {port} "$@"\n'
        )
        ssh.chmod(0o755)
        sshd = shutil.which("sshd", path="/usr/sbin:/usr/bin")
        assert sshd is not None
        self.log = self.folder / "sshd.log"
        command = [sshd, "-D", "-E", str(self.log), "-f", str(self.folder / "sshd_config")]
        self.sshd = subprocess.Popen(command)
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    return
            time.sleep(0.05)
        raise AssertionError(self.log.read_text())

    def save(self) -> None:
        """Lets the stand-ins see what a test changed."""
        box = {name: getattr(self, name) for name in ("vms", "bindings", "broken", "stuck")}
        (self.bin / "box.json").write_text(json.dumps(box))
        ip = self.bin / "ip"
        ip.write_text(f"#!/bin/sh\necho '{json.dumps(self.links)}'\n")
        ip.chmod(0o755)

    def popen(self, request: str, **options: object) -> "subprocess.Popen[bytes]":
        environment = {**os.environ, "SSH_ORIGINAL_COMMAND": request}
        pipes = {name: subprocess.PIPE for name in ("stdin", "stdout", "stderr")}
        options = {"env": environment, **pipes, **options}
        return subprocess.Popen([self.program], **options)  # type: ignore[call-overload, no-any-return]

    def ask(self, request: str, given: bytes = b"") -> tuple[int, dict[str, object], bytes]:
        """The status, the Gateway's own line and what came after it."""
        asked = self.popen(request)
        output, errors = asked.communicate(given, timeout=30)
        assert errors == b""
        line, _, rest = output.partition(b"\n")
        return asked.returncode, json.loads(line), rest

    def refusal(self, request: str) -> tuple[str, str]:
        status, line, rest = self.ask(request)
        assert (status, rest, set(line)) == (1, b"", {"error", "message"})
        return str(line["error"]), str(line["message"])

    def asked(self) -> list[str]:
        """What virsh was asked for, but for the marks between."""
        file = self.bin / "asked"
        lines = file.read_text().splitlines() if file.exists() else []
        return [line for line in lines if not line.startswith("echo")]

    def close(self) -> None:
        for path in (self.state / "masters").iterdir():
            if path.is_socket():
                end = ["/usr/bin/ssh", "-S", str(path), "-O", "exit", "vm"]
                subprocess.run(end, capture_output=True)
        self.sshd.terminate()
        self.sshd.wait()


@pytest.fixture
def box() -> Iterator[Box]:
    # Not tmp_path, which is too long for the name of a socket.
    with tempfile.TemporaryDirectory(prefix="gw", ignore_cleanup_errors=True) as folder:
        made = Box(Path(folder))
        yield made
        made.close()


# --- what it refuses --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "request_",
    [
        "",
        "id",
        "sh -c 'id'",
        "xargs -0 -r rm -rf --",
        "/usr/libexec/openssh/sftp-server",
        "report\n",
        "report\nid",
        " report",
        "report now",
        "start",
        f"start {WEB};id",
        f"start {WEB}\nid",
        f"start {WEB}\n",
        f"start  {WEB}",
        f"start {WEB} {PHONE}",
        f"start {WEB.replace('1', 'A')}",
        "start web",
        "start --all",
        f"destroy {WEB}",
        f"run {WEB}",
        f"run {WEB} ",
        "run -oProxyCommand=id id",
        f"port {WEB} 0",
        f"port {WEB} 022",
        f"port {WEB} 65536",
        f"port {WEB} 123456",
        f"port {WEB} 22 -oProxyCommand=id",
        f"port {WEB} 192.168.1.1:22",
        f"port {WEB} \N{ARABIC-INDIC DIGIT ONE}",
    ],
)
def test_anything_but_the_five_requests_is_refused(box: Box, request_: str) -> None:
    assert box.refusal(request_)[0] == "BAD_REQUEST"
    assert box.asked() == []


@pytest.mark.parametrize(
    ("config", "said"),
    [
        (None, "No such file"),
        ("login = alice", "Invalid value"),
        ("", "a login is a user's name"),
        ('login = "-oProxyCommand=id"', "a login is a user's name"),
        ('login = "alice"\nallow_unclean_netwrok = true', "no setting allow_unclean_netwrok"),
        ('login = "alice"\nallow_unclean_network = "no"', "is true or false"),
        ('login = "alice"\nvm = 3', "[vm.<its name>]"),
        ('login = "alice"\n[vm.web]\nlogn = "fedora"', "[vm.web] has a login and nothing else"),
        ('login = "alice"\n[vm.web]\nlogin = 3', "a login is a user's name"),
    ],
)
def test_a_config_that_is_wrong_refuses_every_request(
    box: Box, config: str | None, said: str
) -> None:
    box.config.unlink()
    if config is not None:
        box.config.write_text(config)
    for request in ("report", f"start {WEB}", f"run {WEB} id", f"port {WEB} 22"):
        code, message = box.refusal(request)
        assert code == "CONFIG_ERROR"
        assert said in message and str(box.config) in message
    assert box.asked() == []


# --- report, start, shutdown ------------------------------------------------------------------


def test_a_report_has_the_box_and_its_vms(box: Box) -> None:
    box.vms[PHONE]["state"] = "shut off"
    box.vms[NOBODY] = {**box.vms[PHONE], "name": "my old one", "state": "paused"}
    box.save()
    asked = box.popen("report")
    assert asked.stdout is not None
    first, second = (json.loads(asked.stdout.readline()) for _ in range(2))
    assert first["version"] == 1
    assert first["vms"] == [
        {"uuid": WEB, "name": "web", "state": "running", "cpu_time": 81230000000},
        {"uuid": PHONE, "name": "phone", "state": "off"},
        {"uuid": NOBODY, "name": "my old one", "state": "other"},
    ]
    assert first["problem"] == ""
    assert first["cores"] == os.cpu_count()
    assert 0 < first["cpu_busy"] < first["cpu_total"] <= second["cpu_total"]
    assert 0 < first["memory_used"] < first["memory_total"]
    assert first["uptime"] < second["uptime"]
    asked.stdout.close()
    asked.wait(timeout=10)
    assert asked.stderr is not None and asked.stderr.read() == b""


def test_a_report_says_what_is_wrong_with_libvirt(box: Box) -> None:
    box.broken = "failed to connect to the hypervisor"
    box.save()
    asked = box.popen("report")
    assert asked.stdout is not None
    said = json.loads(asked.stdout.readline())
    asked.kill()
    assert said["vms"] == [] and "failed to connect to the hypervisor" in said["problem"]
    assert said["memory_total"] > 0


def test_a_vm_is_started_and_shut_down_once(box: Box) -> None:
    for action, once in (("shutdown", f"shutdown {WEB}"), ("start", f"start {WEB}")):
        for _ in range(2):
            assert box.ask(f"{action} {WEB}") == (0, {"ok": True}, b"")
        assert box.asked().count(once) == 1


@pytest.mark.parametrize("request_", ["start {}", "shutdown {}", "run {} id", "port {} 22"])
def test_what_libvirt_refuses(box: Box, request_: str) -> None:
    code, message = box.refusal(request_.format(NOBODY))
    assert code == "NO_SUCH_VM" and NOBODY in message
    box.broken = "failed to connect to the hypervisor"
    box.save()
    code, message = box.refusal(request_.format(WEB))
    assert code == "LIBVIRT_ERROR" and "failed to connect to the hypervisor" in message


def test_a_vm_that_does_not_start(box: Box) -> None:
    box.vms[WEB]["state"] = "shut off"
    box.stuck = "Cannot access storage file"
    box.save()
    code, message = box.refusal(f"start {WEB}")
    assert code == "LIBVIRT_ERROR" and "Cannot access storage file" in message


# --- run --------------------------------------------------------------------------------------


def test_a_command_runs_in_the_vm(box: Box) -> None:
    given = os.urandom(3_000_000)
    assert box.ask(f"run {WEB} cat", given) == (0, {"ok": True}, given)
    assert box.ask(f"run {WEB} echo one\necho \"two  ;\" 'three'; exit 7") == (
        7,
        {"ok": True},
        b"one\ntwo  ; three\n",
    )


def test_a_command_can_not_pass_for_the_gateway(box: Box) -> None:
    fake = '{"error": "NO_SUCH_VM", "message": "x"}'
    status, line, rest = box.ask(f"run {WEB} echo '{fake}'; exit 1")
    assert (status, line, rest) == (1, {"ok": True}, f"{fake}\n".encode())


def test_a_commands_errors_stay_apart(box: Box) -> None:
    output, errors = box.popen(f"run {WEB} echo out; echo err >&2").communicate(timeout=30)
    assert (output, errors) == (b'{"ok": true}\nout\n', b"err\n")


def _in_a_terminal(box: Box, request: str) -> str:
    ours, its = pty.openpty()
    asked = box.popen(request, stdin=its, stdout=its, stderr=its)
    os.close(its)
    said = b""
    while True:
        try:
            said += os.read(ours, 9999)
        except OSError:
            break
    os.close(ours)
    asked.wait(timeout=10)
    return said.decode()


def test_a_terminal_shows_the_command_alone(box: Box) -> None:
    said = _in_a_terminal(box, f"run {WEB} test -t 0 && test -t 1 && echo a terminal")
    assert said == "a terminal\r\n"


def test_a_terminal_shows_an_error_as_text(box: Box) -> None:
    box.vms[WEB]["state"] = "shut off"
    box.save()
    assert _in_a_terminal(box, f"run {WEB} id") == "web is shut off\r\n"


def test_many_commands_share_connections_that_never_get_full(box: Box) -> None:
    def one() -> None:
        results.append(box.ask(f"run {WEB} sleep 2; echo up"))

    results: list[tuple[int, dict[str, object], bytes]] = []
    threads = [threading.Thread(target=one) for _ in range(25)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [(0, {"ok": True}, b"up\n")] * 25
    # Eight on each, where sshd takes ten.
    assert box.log.read_text().count("Accepted publickey") == 4


def test_a_silent_command_ends_when_the_client_hangs_up(box: Box) -> None:
    asked = box.popen(f"run {WEB} sleep 600")
    assert asked.stdout is not None and asked.stdin is not None
    assert json.loads(asked.stdout.readline()) == {"ok": True}
    asked.stdin.close()
    time.sleep(0.5)
    assert asked.poll() is None
    asked.stdout.close()
    asked.wait(timeout=10)
    # Its place is free: the next one needs no other connection.
    assert box.ask(f"run {WEB} echo next")[2] == b"next\n"
    assert not (box.state / "masters" / f"{WEB}.place1").exists()


def test_files_reaches_the_vms_sftp_server(box: Box) -> None:
    servers = "/usr/libexec/openssh/sftp-server /usr/lib/openssh/sftp-server"
    # In sh, as the login shell, which runs the command, may be fish.
    script = f"for s in {servers}; do [ -x $s ] && exec $s; done; exit 127"
    asked = box.popen(f"run {WEB} sh -c '{script}'")
    assert asked.stdin is not None and asked.stdout is not None
    assert json.loads(asked.stdout.readline()) == {"ok": True}
    asked.stdin.write(b"\0\0\0\5\1\0\0\0\3")  # SSH_FXP_INIT, version 3
    asked.stdin.flush()
    answer = asked.stdout.read(9)
    assert answer[4:] == b"\2\0\0\0\3"  # SSH_FXP_VERSION, 3
    asked.communicate(timeout=10)
    assert asked.returncode == 0


# --- port -------------------------------------------------------------------------------------


def test_a_port_where_nothing_listens(box: Box) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        number = free.getsockname()[1]
        asked = box.popen(f"port {WEB} {number}")
        output, errors = asked.communicate(timeout=30)
    # As a program that ends the connection at once: the VM was reached.
    assert (asked.returncode, output) == (255, b'{"ok": true}\n')
    assert errors != b""


def test_a_port_passes_bytes_both_ways(box: Box) -> None:
    given = os.urandom(2_000_000)
    with socket.create_server(("127.0.0.1", 0)) as server:

        def echo() -> None:
            connection, _ = server.accept()
            with connection:
                while data := connection.recv(65536):
                    connection.sendall(data)

        thread = threading.Thread(target=echo)
        thread.start()
        number = server.getsockname()[1]
        assert box.ask(f"port {WEB} {number}", given) == (0, {"ok": True}, given)
        thread.join()


# --- where the VM is --------------------------------------------------------------------------


def test_the_filters_address_counts_and_not_the_leases(box: Box) -> None:
    box.vms[WEB]["lease"] = "127.0.0.77"
    box.save()
    assert box.ask(f"run {WEB} echo here")[2] == b"here\n"
    assert "127.0.0.77" not in (box.bin / "ssh-asked").read_text()


def _no_filter(box: Box) -> None:
    del box.bindings["vnet1"]


def _other_filter(box: Box) -> None:
    box.bindings["vnet1"] = _binding("phone", "127.0.0.9", "no-mac-spoofing")


def _no_ip(box: Box) -> None:
    box.bindings["vnet1"] = _binding("phone", None)


def _same_ip(box: Box) -> None:
    box.bindings["vnet1"] = _binding("phone", HERE_TOO)


def _nic(box: Box) -> None:
    box.links.append({"ifname": "enp1s0", "master": "virbr0"})


def _no_bridge(box: Box) -> None:
    box.vms[WEB]["xml"] = _domain(None, "vnet0")


def _unlisted(box: Box) -> None:
    box.links.clear()


def _no_network(box: Box) -> None:
    box.vms[WEB]["xml"] = "<domain><devices/></domain>"


def _strange_port(box: Box) -> None:
    box.links.append({"ifname": "a;start", "master": "virbr0"})
    box.bindings["a;start"] = _binding("phone", "127.0.0.8")


UNCLEAN = [
    (_no_filter, "phone has no clean-traffic filter"),
    (_other_filter, "phone has no clean-traffic filter"),
    (_no_ip, "phone's clean-traffic filter has no IP"),
    (_same_ip, "phone's filter has web's IP too"),
    (_nic, "the port enp1s0 has no clean-traffic filter"),
    (_no_bridge, "web has a network that is no bridge"),
    (_unlisted, "the box doesn't list the ports of virbr0"),
    (_no_network, "web has no network"),
    (_strange_port, "the port a;start has no clean-traffic filter"),
]


@pytest.mark.parametrize(("change", "why"), UNCLEAN)
def test_a_network_that_is_not_clean(box: Box, change: "object", why: str) -> None:
    assert callable(change)
    # Also with a connection that is up already.
    assert box.ask(f"run {WEB} true")[0] == 0
    change(box)
    box.save()
    for request in (f"run {WEB} id", f"port {WEB} 22"):
        code, message = box.refusal(request)
        assert (code, message) == ("NETWORK_NOT_CLEAN", f"another VM could pose as web: {why}")
    with box.config.open("a") as config:
        config.write("allow_unclean_network = true\n")
    assert box.ask(f"run {WEB} echo allowed") == (0, {"ok": True}, b"allowed\n")


def test_a_vm_that_can_not_be_reached(box: Box) -> None:
    box.vms[WEB]["state"] = "paused"
    box.save()
    assert box.refusal(f"run {WEB} id") == ("VM_NOT_RUNNING", "web is paused")
    # Nothing listens there.
    code, message = box.refusal(f"run {PHONE} id")
    assert code == "VM_UNREACHABLE" and "phone doesn't answer ssh" in message
    (box.folder / "authorized").write_text("")
    box.vms[WEB]["state"] = "running"
    box.save()
    code, message = box.refusal(f"port {WEB} 22")
    assert code == "VM_REFUSED_LOGIN" and "web doesn't accept this box's key" in message


@pytest.mark.parametrize("lease", ["", "127.0.0.1", "169.254.3.4"])
def test_a_vm_with_no_address_yet(box: Box, lease: str) -> None:
    _no_filter(box)
    box.vms[WEB]["lease"] = lease
    box.save()
    with box.config.open("a") as config:
        config.write("allow_unclean_network = true\n")
    assert box.refusal(f"run {WEB} id") == ("VM_UNREACHABLE", "web has no network address yet")


def test_a_vm_may_have_a_login_of_its_own(box: Box) -> None:
    mine = getpass.getuser()
    box.config.write_text(f'login = "nobody-here"\n[vm.web]\nlogin = "{mine}"\n')
    assert box.ask(f"run {WEB} id -un")[2].decode() == f"{mine}\n"
    box.refusal(f"run {PHONE} id")
    assert "User=nobody-here" in (box.bin / "ssh-asked").read_text().splitlines()[-1]
