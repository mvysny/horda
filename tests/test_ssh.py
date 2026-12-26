"""The command line that reaches a host, read back by the real ssh: `ssh -G` says what it would do
with it."""

import shutil
import subprocess
from pathlib import Path

import pytest

from horda.gateway import Keys, watch
from horda.hosts import VM, State, at
from horda.ssh import host_socket
from horda.way import Way

TOWER = at("tower")
WEB = VM(TOWER, "00000000-0000-0000-0000-000000000001", "web", State.RUNNING)

needs_ssh = pytest.mark.skipif(shutil.which("ssh") is None, reason="no ssh here")


def understood(argv: list[str]) -> dict[str, str]:
    output = subprocess.run(["ssh", "-G", *argv[1:]], capture_output=True, text=True, check=True)
    return dict(line.split(" ", 1) for line in output.stdout.splitlines() if " " in line)


def every_way(keys: Keys) -> list[list[str]]:
    way = Way(WEB, keys)
    return [
        watch(keys, TOWER), keys.ask(TOWER, f"port {WEB.uuid} 8080"), way.command("ls"),
        way.login("true"), way.sftp(),
    ]  # fmt: skip


@needs_ssh
def test_a_host_gets_nothing_to_reach_out_with(tmp_path):
    for argv in every_way(Keys(tmp_path)):
        options = understood(argv)
        assert options["forwardagent"] == options["forwardx11"] == "no"
        assert options["permitlocalcommand"] == "no"
        # Pasted from a VM, ssh's own commands after a ~ would be the VM's (R_ssh_escape).
        assert options["escapechar"] == "none"
        assert options["batchmode"] == "yes"


@needs_ssh
def test_only_hordas_own_key_and_the_keys_the_user_accepted_count(tmp_path):
    """Also while there is no such file yet."""
    for argv in every_way(Keys(tmp_path)):
        options = understood(argv)
        assert options["stricthostkeychecking"] == "true"
        assert options["userknownhostsfile"] == str(tmp_path / "known_hosts")
        assert options["globalknownhostsfile"] == "/dev/null"
        assert (options["user"], options["identityfile"]) == ("horda", str(tmp_path / "id_ed25519"))
        assert options["identitiesonly"] == "yes" and options["identityagent"] == "none"
        assert argv[argv.index("-F") + 1] == "none"  # nor anything of ~/.ssh/config


@needs_ssh
def test_only_a_login_gets_a_terminal(tmp_path):
    way = Way(WEB, Keys(tmp_path))
    assert understood(way.login("true"))["requesttty"] == "true"
    assert understood(way.command("ls"))["requesttty"] == "false"


@needs_ssh
def test_all_go_through_the_connection_of_the_hosts_reports(tmp_path):
    """And alone while it is down: see D_shared_connections."""
    socket = str(host_socket(TOWER))
    report, *others = map(understood, every_way(Keys(tmp_path)))
    assert (report["controlmaster"], report["controlpath"]) == ("true", socket)
    assert report["controlpersist"] == "no"  # it would outlive Horda
    for options in others:
        assert (options["controlmaster"], options["controlpath"]) == ("false", socket)
    assert host_socket(at("attic")) != host_socket(TOWER)


@needs_ssh
def test_a_hosts_port_goes_apart_from_its_name(tmp_path):
    """ssh would take `tower:8500` for a name, of a machine that isn't there."""
    options = understood(Keys(tmp_path).ask(at("tower:8500"), "report"))
    assert (options["hostname"], options["port"]) == ("tower", "8500")
    # Two tunnels that end on this computer lead to two hosts.
    assert host_socket(at("localhost:8500")) != host_socket(at("localhost:8501"))


def test_a_folder_with_a_percent_sign_is_no_option_of_sshs():
    argv = Keys(Path("/home/dev/50%")).ask(TOWER, "report")
    assert 'IdentityFile="/home/dev/50%%/id_ed25519"' in argv
