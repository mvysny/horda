"""A box in the window, with the real Gateway on the stand-in for virsh: see `Boxes.gateway`."""

import json
import re

import pytest

from horda import gateway
from horda.boxes import VM, State, at
from tests.desktop import wait_until
from tests.window import button, labels, meters, rows, shown

REPORT = {
    "version": 1,
    "vms": [{"uuid": "0-web", "name": "web", "state": "running", "cpu_time": 7}],
    "problem": "",
    "cores": 8,
    "cpu_busy": 10,
    "cpu_total": 90,
    "memory_used": 2**30,
    "memory_total": 2**34,
    "uptime": 12.5,
}


def test_a_box_shows_its_vms_and_how_busy_it_is(boxes, open_window):
    boxes.vm("tower", "web", "work/shop")
    boxes.vm("tower", "phone", state="off")
    boxes.vm("tower", "Attic <b>1", state="paused")
    window = open_window("tower")
    wait_until(lambda: rows(window).keys() == {"Attic <b>1", "phone", "web"})
    wait_until(lambda: re.search(r"cores.*RAM [0-9.]+ of [0-9]+ GiB", meters(window)))
    wait_until(lambda: rows(window)["web"] == "Running · 2 folders")


def press(window, desktop, name) -> None:
    button(window, name).setFocus()
    wait_until(button(window, name).hasFocus)
    desktop.press(" ")


def test_a_vm_is_started_and_shut_down_through_the_gateway(boxes, open_window, desktop):
    vm = boxes.vm("tower", "phone", "work", state="off")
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


def test_why_the_gateway_does_not_start_or_shut_down_a_vm(boxes, open_window, desktop):
    vm = boxes.vm("tower", "phone", state="off")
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
    boxes, open_window, monkeypatch
):
    monkeypatch.setattr("horda.box_watch.RECONNECT_SECONDS", 1)
    boxes.vm("tower", "phone", state="off")
    config = boxes.gateway("tower").parent / "config.toml"
    right = config.read_text()
    config.write_text(right + "alow_unclean_network = true\n")
    window = open_window("tower")
    wait_until(lambda: "there is no setting alow_unclean_network" in labels(window))
    config.write_text(right)
    wait_until(lambda: "phone" in rows(window), 10)
    assert "there is no setting" not in labels(window)


def test_a_vm_that_another_could_pose_as_is_refused_by_its_box(boxes, open_window):
    """Whatever Horda's preferences say: the box's config decides."""
    web, phone = (boxes.vm("tower", name, "work/shop") for name in ("web", "phone"))
    boxes.filter(web)
    config = boxes.gateway("tower").parent / "config.toml"
    config.write_text(config.read_text().replace("network = true", "network = false"))
    window = open_window("tower")
    why = "another VM could pose as web: phone has no clean-traffic filter"
    wait_until(lambda: rows(window).get("web") == f"Running · No folders yet: {why}")
    boxes.filter(phone)
    wait_until(lambda: rows(window)["web"] == "Running · 2 folders", 15)


def test_a_vm_that_refuses_the_boxs_login_says_which_key_it_needs(boxes, open_window):
    web = boxes.vm("tower", "web", "work/shop")
    (web / "refuses-login").touch()
    key = boxes.gateway("tower").parent / "state/id_ed25519.pub"
    key.write_text("ssh-ed25519 AAAA horda@tower\n")
    window = open_window("tower")
    wait_until(lambda: "ssh-ed25519 AAAA horda@tower" in rows(window).get("web", ""))
    assert "web doesn't let this box in. Put its key into" in rows(window)["web"]
    assert "setup" not in rows(window)["web"]


def test_a_box_that_refuses_hordas_key_is_not_asked_again_at_once(boxes, open_window, monkeypatch):
    """Its sshd would take no connection from this computer any more, the user's own neither."""
    monkeypatch.setattr("horda.box_watch.RECONNECT_SECONDS", 0.2)
    boxes.vm("tower", "phone", state="off")
    refuses = boxes.box("tower") / "refuses-horda"
    refuses.touch()
    window = open_window("tower")
    wait_until(
        lambda: "tower doesn't let Horda in: the Gateway's setup has to run" in labels(window)
    )
    refuses.unlink()
    with pytest.raises(AssertionError):
        wait_until(lambda: "phone" in rows(window), 2)


def test_who_refused_whom():
    """A VM may refuse the box in the words in which a box refuses Horda."""
    tower = at("tower:8500")
    denied = "Permission denied (publickey)."
    assert "the Gateway's setup has to run there" in gateway.advice(tower, f"horda@tower: {denied}")
    inside = f"alice@192.168.122.11: {denied}"
    assert gateway.advice(tower, inside) == inside


def test_reads_a_report():
    tower = at("tower")
    report = gateway.parse_report(tower, json.dumps(REPORT))
    assert report.vms == (VM(tower, "0-web", "web", State.RUNNING),)
    assert (report.vm_cpu, report.cores, report.memory_total) == ({"0-web": 7}, 8, 2**34)
    with pytest.raises(gateway.GatewayError, match="no such file"):
        gateway.parse_report(tower, '{"error": "CONFIG_ERROR", "message": "no such file"}')


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"version": 2}, "speaks version 2 and this Horda version 1: Horda needs an update"),
        ({"cores": None, "vms": 3}, "tower's Gateway reports what Horda can't read"),
        ({"vms": [{"uuid": "0-web", "name": "web", "state": "asleep"}]}, "can't read: .*asleep"),
    ],
)
def test_a_report_that_horda_can_not_read(change, problem):
    with pytest.raises(ValueError, match=problem):
        gateway.parse_report(at("tower"), json.dumps(REPORT | change))
