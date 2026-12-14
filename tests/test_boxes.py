import pytest

from horda.boxes import LOCAL, VM, State, at, parse_address, parse_report

TOWER = at("tower")
WEB, PHONE, OLD = (f"00000000-0000-0000-0000-00000000000{i}" for i in (1, 2, 3))


def report(*lines: str, cpu: str = "10 0 10 70 10 0 0 0 5 0"):
    numbers = [f"cpu  {cpu}", "MemTotal:       4096 kB", "MemAvailable:   1024 kB"]
    return parse_report(TOWER, [*numbers, *lines])


def test_reads_the_vms_and_their_states():
    vms = report(
        f"vm {WEB} web", f"vm {PHONE} My phone", f"vm {OLD} Old", "vm ",
        f"off {OLD}", "off ", f"running {WEB}", "running ",
    ).vms  # fmt: skip
    assert vms == (
        VM(TOWER, PHONE, "My phone", State.OTHER),
        VM(TOWER, OLD, "Old", State.OFF),
        VM(TOWER, WEB, "web", State.RUNNING),
    )


def test_whatever_is_not_a_vm_is_a_complaint():
    answer = report("vm ", "vm error: failed to connect to the hypervisor")
    assert answer.vms == ()
    assert answer.problem == "error: failed to connect to the hypervisor"


def test_cpu_is_the_share_between_two_reports():
    # Of 100 more ticks, 25 were busy; guest time is in user time already.
    later = report(cpu="30 0 15 135 20 0 0 0 25 0")
    assert later.cpu_since(report()) == 0.25
    assert later.cpu_since(later) == 0


def test_memory_that_programs_could_get_is_not_used():
    assert (report().memory_used, report().memory_total) == (3072 * 1024, 4096 * 1024)


def test_a_box_that_is_not_linux_is_an_error():
    with pytest.raises(ValueError, match="the way Linux does"):
        parse_report(TOWER, ["vm "])


@pytest.mark.parametrize(
    ("printed", "address"),
    [
        ("", None),
        (" Name  MAC address  Protocol  Address\n-------\n", None),
        (" vnet0 52:54:00:aa:bb:cc ipv4 192.168.122.3/24\n", "192.168.122.3"),
        (" vnet0 52:54:00:aa:bb:cc ipv4 10.0.0.7/0\n", "10.0.0.7"),
        (" vnet0 52:54:00:aa:bb:cc ipv6 fe80::1/64\n - - ipv6 fd00::7/64\n", "fd00::7"),
    ],
)
def test_finds_the_address(printed, address):
    assert parse_address(printed) == address


@pytest.mark.parametrize("host", ["tower", "dev@tower.lan", "dev@192.168.1.5", " tower "])
def test_takes_a_hostname(host):
    assert at(host).host == host.strip()


@pytest.mark.parametrize("host", ["", "-oProxyCommand=x", "a b", "tower;reboot", "$(id)", "%h"])
def test_refuses_what_is_not_a_hostname(host):
    with pytest.raises(ValueError, match="not a hostname"):
        at(host)


def test_a_vm_says_which_box_it_is_on_unless_it_is_this_one():
    assert VM(TOWER, WEB, "web", State.OFF).label == "web on tower"
    assert VM(LOCAL, WEB, "web", State.OFF).label == "web"


def test_a_copy_of_a_vm_on_another_box_is_another_vm():
    copies = [VM(box, WEB, "web", State.OFF) for box in (LOCAL, TOWER, at("attic"))]
    assert len({vm.id for vm in copies}) == 3
    assert all("/" not in vm.id and not vm.id.startswith(".") for vm in copies)
