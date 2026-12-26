from dataclasses import replace

import pytest

from horda.hosts import VM, Report, State, at

TOWER = at("tower")
WEB, PHONE, OLD = (
    VM(TOWER, f"00000000-0000-0000-0000-00000000000{i}", name, State.RUNNING)
    for i, name in ((1, "web"), (2, "phone"), (3, "old"))
)
REPORT = Report(
    vms=(OLD, PHONE, WEB),
    problem="",
    cpu_busy=30,
    cpu_total=100,
    cores=8,
    memory_used=3 * 2**30,
    memory_total=2**34,
    uptime=100.0,
    vm_cpu={WEB.uuid: 7_000_000_000, PHONE.uuid: 9_000_000_000},
)


def test_cpu_is_the_cores_at_work_between_two_reports():
    later = replace(REPORT, cpu_busy=55, cpu_total=200)
    assert later.cores_since(REPORT) == 0.25 * 8
    assert later.cores_since(later) == 0


def test_a_vms_cpu_is_the_cores_it_used_between_two_reports():
    # web was busy on one and a half cores for two seconds, phone started anew, and old started.
    used = {WEB.uuid: 10_000_000_000, PHONE.uuid: 1_000_000_000, OLD.uuid: 5}
    later = replace(REPORT, uptime=102.0, vm_cpu=used)
    assert [later.vm_cores_since(REPORT, vm) for vm in (WEB, PHONE, OLD)] == [1.5, None, None]
    assert later.vm_cores_since(later, WEB) is None


@pytest.mark.parametrize(
    ("name", "address"),
    [
        ("tower", ("tower", None)),
        ("dev@tower.lan", ("dev@tower.lan", None)),
        ("dev@192.168.1.5", ("dev@192.168.1.5", None)),
        (" tower ", ("tower", None)),
        ("tower:8500", ("tower", "8500")),
        # Never a name to look up: a Flatpak may not know it.
        ("localhost", ("127.0.0.1", None)),
        ("Localhost:8500", ("127.0.0.1", "8500")),
        ("dev@localhost:65535", ("dev@localhost", "65535")),
        ("fe80::1", ("fe80::1", None)),
        ("dev@fd00::7", ("dev@fd00::7", None)),
        ("fd00::ab", ("fd00::ab", None)),
    ],
)
def test_takes_a_hostname_and_a_port_after_it(name, address):
    """The port is part of the host's name: two tunnels on one computer lead to two hosts."""
    assert at(name).name == name.strip().lower()
    assert at(name).address == address


def test_the_case_of_a_hosts_name_does_not_count():
    """Nor does it for ssh, which says `tower` and looks for tower's key."""
    assert at("Tower.LAN:8500") == at("tower.lan:8500")
    assert at("Tower").name == "tower"


@pytest.mark.parametrize("name", ["", "-oProxyCommand=x", "a b", "tower;reboot", "$(id)", "%h"])
def test_refuses_what_is_not_a_hostname(name):
    with pytest.raises(ValueError, match="not a hostname"):
        at(name)


@pytest.mark.parametrize("name", ["tower:", "tower:ssh", "tower:0", "tower:65536", "dev@tower:-1"])
def test_refuses_what_is_not_a_port(name):
    with pytest.raises(ValueError, match="no port after its colon"):
        at(name)


def test_a_vm_says_which_host_it_is_on():
    assert WEB.label == "web on tower"


def test_a_copy_of_a_vm_on_another_host_is_another_vm():
    copies = [replace(WEB, host=host) for host in (at("localhost"), TOWER, at("attic"))]
    assert len({vm.id for vm in copies}) == 3
    assert all("/" not in vm.id and not vm.id.startswith(".") for vm in copies)


def test_a_vm_asked_after_its_host_has_stopped_leaves_the_users_tmux_alone(hosts):
    # As by a terminal that was closed while it still made its session.
    vm = hosts.vm("tower", "web")
    hosts.stop()
    hosts.tmux_in(vm, "new-session", "-d", "-s", "late")
    assert hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}") == "late\n"
