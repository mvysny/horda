import pytest

from horda.boxes import (
    LOCAL,
    VM,
    Network,
    State,
    at,
    locate_command,
    parse_address,
    parse_network,
    parse_report,
)

TOWER = at("tower")
WEB, PHONE, OLD = (f"00000000-0000-0000-0000-00000000000{i}" for i in (1, 2, 3))


def report(*lines: str, cpu: str = "10 0 10 70 10 0 0 0 5 0"):
    numbers = [f"cpu  {cpu}", "cores 8", "MemTotal:       4096 kB", "MemAvailable:   1024 kB"]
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


def test_cpu_is_the_cores_at_work_between_two_reports():
    # Of 100 more ticks, 25 were busy; guest time is in user time already.
    later = report(cpu="30 0 15 135 20 0 0 0 25 0")
    assert later.cores_since(report()) == 0.25 * 8
    assert later.cores_since(later) == 0


def test_a_vms_cpu_is_the_cores_it_used_between_two_reports():
    def at(uptime: str, *times: tuple[str, int]):
        stats = (f"stats Domain: '{name}'\nstats   cpu.time={time}\nstats " for name, time in times)
        vms = [f"vm {WEB} web", f"vm {PHONE} My phone", f"vm {OLD} Old"]
        lines = [line for each in stats for line in each.split("\n")]
        return report(*vms, f"uptime {uptime} 99.0", *lines)

    before = at("100.00", ("web", 7_000_000_000), ("My phone", 9_000_000_000))
    # web was busy on one and a half cores for two seconds, My phone started anew, and Old started.
    later = at("102.00", ("web", 10_000_000_000), ("My phone", 1_000_000_000), ("Old", 5))
    used = {vm.name: later.vm_cores_since(before, vm) for vm in later.vms}
    assert used == {"web": 1.5, "My phone": None, "Old": None}
    assert later.vm_cores_since(later, later.vms[0]) is None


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


LISTED = " vnet0 52:54:00:aa:bb:cc ipv4 192.168.122.3/24\n\n"


def test_what_follows_the_addresses_is_no_address():
    assert parse_address("\nhorda: domain\n10.6.6.6\n") is None
    assert parse_address(f"{LISTED}horda: links\n10.6.6.6\n") == "192.168.122.3"


def test_the_box_is_asked_in_a_command_that_any_login_shell_hands_to_sh():
    """No single quote and no backslash, see ssh.in_sh."""
    command = locate_command(VM(TOWER, WEB, "web", State.RUNNING))
    assert "'" not in command and "\\" not in command


# As virsh 12.0 and iproute2 6.19 print them, for `web` on the port vnet1 and `phone` on vnet2.
DOMAIN = """<domain type='kvm' id='3'>
  <name>web</name>
  <devices>
    <interface type='network'>
      <mac address='52:54:00:02:da:91'/>
      <source network='default' portid='841ca0d8-d564-40b1-ae87-fa65185a8f7a' bridge='virbr0'/>
      <target dev='vnet1'/>
      <model type='virtio'/>
    </interface>
  </devices>
</domain>
"""
LINKS = (
    '[{"ifindex":1,"ifname":"lo","flags":["LOOPBACK","UP"],"link_type":"loopback"},'
    '{"ifindex":2,"ifname":"enp1s0","link_type":"ether"},'
    '{"ifindex":3,"ifname":"virbr0","link_type":"ether"},'
    '{"ifindex":4,"ifname":"vnet1","master":"virbr0","link_type":"ether"},'
    '{"ifindex":5,"ifname":"vnet2","master":"virbr0","link_type":"ether"}]'
)
PORTS = """Domain: 'web'
  net.count=1
  net.0.name=vnet1
  net.0.rx.bytes=18719

Domain: 'phone'
  net.count=1
  net.0.name=vnet2
  net.0.rx.bytes=32747

"""


def binding(port: str, owner: str, *ips: str, filter: str = "clean-traffic") -> str:
    parameters = "".join(f"    <parameter name='IP' value='{ip}'/>\n" for ip in ips)
    return f"""horda: binding
<filterbinding>
  <owner>
    <name>{owner}</name>
    <uuid>{WEB}</uuid>
  </owner>
  <portdev name='{port}'/>
  <mac address='52:54:00:02:da:91'/>
  <filterref filter='{filter}'>
{parameters}    <parameter name='MAC' value='52:54:00:02:da:91'/>
  </filterref>
</filterbinding>
"""


def network(
    *bindings: str, domain: str = DOMAIN, links: str = LINKS, ports: str = PORTS
) -> Network:
    printed = f"{LISTED}horda: domain\n{domain}horda: links\n{links}\nhorda: ports\n{ports}"
    return parse_network(VM(LOCAL, WEB, "web", State.RUNNING), printed + "".join(bindings))


CLEAN = (binding("vnet1", "web", "192.168.122.3"), binding("vnet2", "phone", "192.168.122.4"))


def test_a_network_is_clean_where_every_port_of_the_bridge_keeps_its_vm_to_an_ip_of_its_own():
    assert network(*CLEAN) == Network("192.168.122.3", ())


def test_the_address_is_the_filters_not_the_leases():
    clean = network(binding("vnet1", "web", "192.168.122.9"), CLEAN[1])
    assert clean == Network("192.168.122.9", ())


@pytest.mark.parametrize(
    ("bindings", "unclean"),
    [
        ((CLEAN[0],), "phone has no clean-traffic filter"),
        ((CLEAN[1],), "web has no clean-traffic filter"),
        ((CLEAN[0], binding("vnet2", "phone")), "phone's clean-traffic filter has no IP"),
        (
            (CLEAN[0], binding("vnet2", "phone", "192.168.122.4", filter="allow-arp")),
            "phone has no clean-traffic filter",
        ),
        (
            (CLEAN[0], binding("vnet2", "phone", "192.168.122.4", "192.168.122.3")),
            "phone's filter has web's IP too",
        ),
        ((CLEAN[0], binding("vnet2", "phone", "192.168.122.3")), "phone's filter has web's IP too"),
    ],
)
def test_a_network_is_unclean_where_another_vm_could_pose_as_this_one(bindings, unclean):
    assert network(*bindings) == Network(None, (unclean,))


def test_another_vm_may_take_the_ip_of_a_third_one():
    """Only the VM's own IP counts."""
    third = binding("vnet3", "laptop", "192.168.122.4")
    assert network(*CLEAN, third) == Network("192.168.122.3", ())


def test_a_port_of_no_vm_is_named_by_itself():
    """Such as the box's NIC on a bridge to the LAN."""
    links = LINKS.replace("]", ',{"ifname":"enp3s0","master":"virbr0"}]')
    assert network(*CLEAN, links=links) == Network(
        None, ("the port enp3s0 has no clean-traffic filter",)
    )


def test_the_vm_is_on_a_bridge_or_it_is_never_clean():
    macvtap = DOMAIN.replace("bridge='virbr0'", "").replace("type='network'", "type='direct'")
    assert network(*CLEAN, domain=macvtap) == Network(
        None, ("web has a network that is no bridge",)
    )
    nothing = DOMAIN.replace("<interface", "<x").replace("</interface>", "</x>")
    assert network(*CLEAN, domain=nothing) == Network(None, ("web has no network",))


def test_a_box_that_does_not_say_is_never_clean():
    assert network(*CLEAN, domain="") == Network(None, ("virsh doesn't describe web",))
    assert network(*CLEAN, links="ip: command not found") == Network(
        None, ("the box doesn't list the ports of virbr0",)
    )


def test_one_clean_network_of_a_vm_is_enough():
    second = DOMAIN.replace(
        "  </devices>",
        "    <interface type='bridge'><source bridge='br0'/><target dev='vnet9'/></interface>\n"
        "  </devices>",
    )
    links = LINKS.replace("]", ',{"ifname":"vnet9","master":"br0"}]')
    ports = PORTS.replace("  net.0.name=vnet1\n", "  net.0.name=vnet1\n  net.1.name=vnet9\n")
    assert network(*CLEAN, domain=second, links=links, ports=ports) == Network("192.168.122.3", ())
    assert network(CLEAN[0], domain=second, links=links, ports=ports) == Network(
        None, ("phone has no clean-traffic filter", "web has no clean-traffic filter")
    )


@pytest.mark.parametrize(
    ("host", "address"),
    [
        ("tower", ("tower", None)),
        ("dev@tower.lan", ("dev@tower.lan", None)),
        ("dev@192.168.1.5", ("dev@192.168.1.5", None)),
        (" tower ", ("tower", None)),
        ("tower:8500", ("tower", "8500")),
        ("dev@localhost:65535", ("dev@localhost", "65535")),
        ("fe80::1", ("fe80::1", None)),
        ("dev@fd00::7", ("dev@fd00::7", None)),
    ],
)
def test_takes_a_hostname_and_a_port_after_it(host, address):
    """The port is part of the box's name: two tunnels on one computer lead to two boxes."""
    assert at(host).host == host.strip()
    assert at(host).address == address


@pytest.mark.parametrize("host", ["", "-oProxyCommand=x", "a b", "tower;reboot", "$(id)", "%h"])
def test_refuses_what_is_not_a_hostname(host):
    with pytest.raises(ValueError, match="not a hostname"):
        at(host)


@pytest.mark.parametrize("host", ["tower:", "tower:ssh", "tower:0", "tower:65536", "dev@tower:-1"])
def test_refuses_what_is_not_a_port(host):
    with pytest.raises(ValueError, match="no port after its colon"):
        at(host)


def test_a_vm_says_which_box_it_is_on_unless_it_is_this_one():
    assert VM(TOWER, WEB, "web", State.OFF).label == "web on tower"
    assert VM(LOCAL, WEB, "web", State.OFF).label == "web"


def test_a_copy_of_a_vm_on_another_box_is_another_vm():
    copies = [VM(box, WEB, "web", State.OFF) for box in (LOCAL, TOWER, at("attic"))]
    assert len({vm.id for vm in copies}) == 3
    assert all("/" not in vm.id and not vm.id.startswith(".") for vm in copies)
