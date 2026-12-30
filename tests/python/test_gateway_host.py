"""A host in the window, with the real Gateway on the stand-in for virsh: see `Hosts.gateway`."""

import json
import re
from urllib.parse import urlsplit

import pytest

from horda import gateway, process, ssh
from horda.code_server import can_listen, local_port
from horda.gateway import Keys
from horda.hosts import VM, State, at
from horda.way import Way
from tests.support.desktop import wait_until
from tests.support.window import (
    button,
    fetch,
    labels,
    meters,
    open_folder,
    page,
    rows,
    shown,
    takes_keys,
)

WEB_ID = "0d2c1f6e-8a51-4a4e-9a53-3b1f0c7d9e21"


@pytest.fixture(autouse=True)
def real_gateway(hosts) -> None:
    hosts.use_the_real_gateway()


REPORT = {
    "version": 1,
    "vms": [{"uuid": WEB_ID, "name": "web", "state": "running", "cpu_time": 7}],
    "problem": "",
    "cores": 8,
    "cpu_busy": 10,
    "cpu_total": 90,
    "memory_used": 2**30,
    "memory_total": 2**34,
    "uptime": 12.5,
}


def test_a_host_shows_its_vms_and_how_busy_it_is(hosts, open_window):
    hosts.vm("tower", "web", "work/shop")
    hosts.vm("tower", "phone", state="off")
    hosts.vm("tower", "Attic <b>1", state="paused")
    window = open_window("tower")
    wait_until(lambda: rows(window).keys() == {"Attic <b>1", "phone", "web"})
    wait_until(lambda: re.search(r"cores.*RAM [0-9.]+ of [0-9]+ GiB", meters(window)))
    wait_until(lambda: rows(window)["web"] == "Running · 2 folders")


def press(window, desktop, name) -> None:
    button(window, name).setFocus()
    wait_until(button(window, name).hasFocus)
    desktop.press(" ")


def test_a_vm_is_started_and_shut_down_through_the_gateway(hosts, open_window, desktop):
    vm = hosts.vm("tower", "phone", "work", state="off")
    window = open_window("tower")
    wait_until(lambda: "phone" in rows(window))
    press(window, desktop, "Start")
    wait_until(lambda: rows(window)["phone"] == "Running · 1 folder", 10)
    assert (vm / "state").read_text() == "running\n"
    press(window, desktop, "Shut down")
    wait_until((vm / "asked-to-shut-down").exists)
    wait_until(lambda: "Shutting down…" in rows(window)["phone"])
    (vm / "state").write_text("off\n")
    wait_until(lambda: shown(window, "Start"), 10)


def test_why_the_gateway_does_not_start_or_shut_down_a_vm(hosts, open_window, desktop):
    vm = hosts.vm("tower", "phone", state="off")
    (vm / "cannot-start").touch()
    (vm / "cannot-shut-down").touch()
    window = open_window("tower")
    wait_until(lambda: "phone" in rows(window))
    press(window, desktop, "Start")
    wait_until(lambda: "It didn't start: error: Failed to start domain" in rows(window)["phone"])
    (vm / "state").write_text("running\n")
    wait_until(lambda: shown(window, "Shut down"), 10)
    press(window, desktop, "Shut down")
    wait_until(lambda: "It didn't shut down: error: Failed to shutdown" in rows(window)["phone"])


def test_a_gateway_with_a_broken_config_says_so_until_it_is_repaired(
    hosts, open_window, monkeypatch
):
    monkeypatch.setattr("horda.host_watch.RECONNECT_SECONDS", 1)
    hosts.vm("tower", "phone", state="off")
    config = hosts.gateway("tower").parent / "config.toml"
    right = config.read_text()
    config.write_text(right + "alow_unclean_network = true\n")
    window = open_window("tower")
    wait_until(lambda: "there is no setting alow_unclean_network" in labels(window))
    config.write_text(right)
    wait_until(lambda: "phone" in rows(window), 10)
    assert "there is no setting" not in labels(window)


def test_a_vm_that_another_could_pose_as_is_refused_by_its_host(hosts, open_window):
    """Whatever Horda's preferences say: the host's config decides."""
    web, phone = (hosts.vm("tower", name, "work/shop") for name in ("web", "phone"))
    hosts.filter(web)
    config = hosts.gateway("tower").parent / "config.toml"
    config.write_text(config.read_text().replace("network = true", "network = false"))
    window = open_window("tower")
    why = "another VM could pose as web: phone has no clean-traffic filter"
    wait_until(lambda: rows(window).get("web") == f"Running · No folders yet: {why}")
    hosts.filter(phone)
    wait_until(lambda: rows(window)["web"] == "Running · 2 folders", 15)


def test_a_vm_that_refuses_the_hosts_login_says_which_key_it_needs(hosts, open_window):
    web = hosts.vm("tower", "web", "work/shop")
    (web / "refuses-login").touch()
    key = hosts.gateway("tower").parent / "state/id_ed25519.pub"
    key.write_text("ssh-ed25519 AAAA horda@tower\n")
    window = open_window("tower")
    wait_until(lambda: "ssh-ed25519 AAAA horda@tower" in rows(window).get("web", ""))
    assert "web doesn't let this host in. Put its key into" in rows(window)["web"]
    assert "setup" not in rows(window)["web"]


def test_a_host_that_refuses_hordas_key_is_not_asked_again_at_once(hosts, open_window, monkeypatch):
    """Its sshd would take no connection from the client machine any more, the user's own
    neither."""
    monkeypatch.setattr("horda.host_watch.RECONNECT_SECONDS", 0.2)
    hosts.vm("tower", "phone", state="off")
    refuses = hosts.host("tower") / "refuses-horda"
    refuses.touch()
    window = open_window("tower")
    wait_until(
        lambda: "tower doesn't let Horda in: the Gateway's setup has to run" in labels(window)
    )
    refuses.unlink()
    with pytest.raises(AssertionError):
        wait_until(lambda: "phone" in rows(window), 2)


def test_nothing_else_comes_with_the_key_that_a_host_refused(
    hosts, open_window, desktop, code_server, monkeypatch
):
    monkeypatch.setattr("horda.server.RETRY_SECONDS", 0.2)
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    (hosts.host("tower") / "refuses-horda").touch()
    end_the_connection(window)
    wait_until(lambda: "web on tower: tower doesn't let Horda in" in labels(window), 10)
    wait_until(lambda: "Trying again" in labels(window))
    asked = []
    monkeypatch.setattr(Keys, "ask", lambda *args, **more: asked.append(args) or ["false"])
    with pytest.raises(AssertionError):
        wait_until(lambda: asked, 2)


# --- code-server's page and the apps' ---------------------------------------------------------


def shows_the_page(hosts, open_window, desktop, code_server, monkeypatch):
    """A window with the page of `shop` on `web`, whose start of the VM is in its file `boot`."""
    monkeypatch.setattr(
        "horda.tunnel.WATCH", ssh.in_sh("cat ../boot; while echo ready; do sleep 0.2; done")
    )
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "boot").write_text("first\n")
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window), 10)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    return window


def end_the_connection(window) -> None:
    """As if the network was gone for a moment: what watches the VM ends, and the host's report."""
    for each in list(process._running):
        if each.program() == "ssh":
            each.kill()


def test_a_page_stays_while_the_vm_is_out_of_reach_for_a_moment(
    hosts, open_window, desktop, code_server, monkeypatch
):
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    home = hosts.root / "tower/web/home"
    home.rename(home.with_name("away"))
    end_the_connection(window)
    wait_until((hosts.root / "refused").exists, 10)
    home.with_name("away").rename(home)
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/shop:xy")
    desktop.type("u")
    wait_until(lambda: page(window) == "/home/work:", 10)


def test_a_page_ends_once_the_vm_is_out_of_reach_for_long(
    hosts, open_window, desktop, code_server, monkeypatch
):
    monkeypatch.setattr("horda.tunnel.PATIENCE_SECONDS", 2)
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    home = hosts.root / "tower/web/home"
    home.rename(home.with_name("away"))
    end_the_connection(window)
    wait_until(lambda: "Connection refused" in labels(window), 10)
    assert "Trying again" in labels(window)


def test_a_page_ends_at_once_with_its_vm(hosts, open_window, desktop, code_server, monkeypatch):
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    (hosts.root / "tower/web/state").write_text("off\n")
    end_the_connection(window)
    wait_until(lambda: "Trying again" in labels(window) or "web is off" in labels(window), 10)


def test_a_page_comes_anew_once_its_vm_was_started_anew(
    hosts, open_window, desktop, code_server, monkeypatch
):
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    (hosts.root / "tower/web/boot").write_text("second\n")
    end_the_connection(window)
    wait_until(
        lambda: page(window) == "/home/work/shop:", 15, lambda: (page(window), labels(window))
    )


def test_an_app_opens_through_the_gateway(hosts, open_window, desktop, code_server, monkeypatch):
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    desktop.type("p")
    opened = hosts.root / "opened"
    wait_until(opened.exists, 10)
    address = opened.read_text().removeprefix("open ").strip()
    assert fetch(address) == b"the app"
    button(window, "Close Tab").click()
    wait_until(lambda: can_listen(urlsplit(address).port))


def test_says_why_an_app_does_not_open_through_the_gateway(
    hosts, open_window, desktop, code_server, monkeypatch
):
    window = shows_the_page(hosts, open_window, desktop, code_server, monkeypatch)
    (hosts.root / "tower/web/refuses-login").touch()
    desktop.type("p")
    wait_until(
        lambda: "didn't open: web doesn't let this host in" in labels(window),
        10,
        lambda: labels(window),
    )
    assert not (hosts.root / "opened").exists()


def test_only_the_vms_own_localhost_is_reached(tmp_path):
    web = VM(at("tower"), "0-web", "web", State.RUNNING)
    with pytest.raises(ValueError, match="bind-addr to 127"):
        Way(web, Keys(tmp_path)).dig(20001, "10.0.0.7", 8080, print, print)


POSES = "echo 'horda@tower: Permission denied (publickey).' >&2; exit 255"
"""What a VM runs that wants Horda to take its words for those of the ssh to its host."""


def test_a_vm_can_not_pass_its_words_off_as_its_hosts(hosts, tmp_path):
    vm = hosts.vm("tower", "web")
    keys = Keys(tmp_path / "keys")
    web = VM(at("tower"), (vm / "uuid").read_text().strip(), "web", State.RUNNING)
    answers: list[process.Answer] = []
    Way(web, keys).ask(POSES, answers.append)
    Way(web, keys).ask("echo 'Host key verification failed.' >&2; exit 255", answers.append)
    wait_until(lambda: len(answers) == 2)
    said = {(answer.error, answer.status) for answer in answers}
    assert said == {
        ("horda@tower: Permission denied (publickey).", 255),
        ("Host key verification failed.", 255),
    }
    assert keys.refused == {}


def test_nor_as_a_page_of_it_opens(hosts, tmp_path, monkeypatch):
    vm = hosts.vm("tower", "web")
    keys = Keys(tmp_path / "keys")
    web = VM(at("tower"), (vm / "uuid").read_text().strip(), "web", State.RUNNING)
    monkeypatch.setattr("horda.tunnel.WATCH", POSES)
    ended: list[str] = []
    Way(web, keys).dig(local_port(web), "localhost", 8080, print, ended.append)
    wait_until(lambda: ended)
    assert ended == ["horda@tower: Permission denied (publickey)."]
    assert keys.refused == {}


def test_who_refused_whom():
    """A VM may refuse the host in the words in which a host refuses Horda."""
    tower = at("Tower:8500")
    denied = "Permission denied (publickey)."
    assert "the Gateway's setup has to run there" in gateway.advice(tower, f"horda@tower: {denied}")
    # As sshd's AllowUsers does, though the setup ran.
    assert "an AllowUsers without horda" in gateway.advice(tower, f"horda@tower: {denied}")
    here = gateway.advice(at("localhost"), f"horda@127.0.0.1: {denied}")
    assert here.startswith("localhost doesn't let Horda in")
    inside = f"alice@192.168.122.11: {denied}"
    assert gateway.advice(tower, inside) == inside


def test_reads_a_report():
    tower = at("tower")
    report = gateway.parse_report(tower, json.dumps(REPORT))
    assert report.vms == (VM(tower, WEB_ID, "web", State.RUNNING),)
    assert (report.vm_cpu, report.cores, report.memory_total) == ({WEB_ID: 7}, 8, 2**34)
    with pytest.raises(gateway.GatewayError, match="no such file"):
        gateway.parse_report(tower, '{"error": "CONFIG_ERROR", "message": "no such file"}')


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"version": 2}, "speaks version 2 and this Horda version 1: Horda needs an update"),
        ({"cores": None, "vms": 3}, "tower's Gateway reports what Horda can't read"),
        ({"vms": [{"uuid": WEB_ID, "name": "web", "state": "asleep"}]}, "can't read: .*asleep"),
        # It becomes the name of a folder on the client machine, among other things.
        ({"vms": [{"uuid": "/home/alice/x", "name": "web", "state": "off"}]}, "can't read"),
        ({"vms": [{"uuid": f"../{WEB_ID}", "name": "web", "state": "off"}]}, "can't read"),
        ({"vms": [{"uuid": 7, "name": "web", "state": "off"}]}, "can't read"),
    ],
)
def test_a_report_that_horda_can_not_read(change, problem):
    with pytest.raises(ValueError, match=problem):
        gateway.parse_report(at("tower"), json.dumps(REPORT | change))
