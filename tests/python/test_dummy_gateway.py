"""The dummy Gateway of tests/support/bin/gateway says what the real one says, as most tests stand
on it."""

import json
import os
import subprocess

import pytest

RUNNING, OFF, NOBODY = "{web}", "{phone}", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
NAMES = ("web", "phone", 'Attic "<b>\\1')


def said(hosts, request: str) -> tuple[int, dict[str, object], str]:
    """The status, the Gateway's own line and what came after it."""
    ids = {name: (hosts.root / "tower" / name / "uuid").read_text().strip() for name in NAMES}
    environment = {**os.environ, "SSH_ORIGINAL_COMMAND": request.format(**ids)}
    asked = subprocess.run(
        [hosts.gateway("tower")], env=environment, input="to it", capture_output=True, text=True
    )
    line, _, rest = asked.stdout.partition("\n")
    answer = json.loads(line)
    if "message" in answer:
        answer["message"] = once(answer["message"])
    return asked.returncode, answer, rest


def once(error: str) -> str:
    """The stand-in for virsh says why it reaches no libvirt at each command of a request."""
    return error.split("\n\n")[0]


@pytest.fixture
def tower(hosts):
    hosts.vm("tower", NAMES[0], "work/shop")
    hosts.vm("tower", NAMES[1], state="off")
    hosts.vm("tower", NAMES[2], state="paused")
    return hosts.root / "tower"


@pytest.mark.parametrize(
    ("request_", "files"),
    [
        (f"run {RUNNING} pwd; cat; echo two\nexit 3", {}),
        (f"run {RUNNING} true", {"web/refuses-login": ""}),
        (f"run {RUNNING} true", {"web/address": ""}),
        (f"run {RUNNING} true", {"broken": ""}),
        (f"run {OFF} true", {}),
        (f"run {NOBODY} true", {}),
        (f"port {RUNNING} 1", {}),
        (f"port {OFF} 8080", {}),
        (f"start {OFF}", {}),
        (f"start {OFF}", {"phone/ends-at-once": ""}),
        (f"start {OFF}", {"phone/cannot-start": ""}),
        (f"start {RUNNING}", {"web/cannot-start": ""}),
        (f"start {NOBODY}", {}),
        (f"shutdown {RUNNING}", {}),
        (f"shutdown {RUNNING}", {"web/cannot-shut-down": ""}),
        (f"shutdown {OFF}", {"phone/cannot-shut-down": ""}),
        ("reboot", {}),
        ("", {}),
    ],
)
def test_it_answers_as_the_real_one(hosts, tower, request_, files):
    def answered() -> tuple[object, ...]:
        (tower / "phone/state").write_text("off\n")
        for name, text in files.items():
            (tower / name).write_text(text)
        asked = tower / "web/asked-to-shut-down"
        asked.unlink(missing_ok=True)
        answer = said(hosts, request_)
        return *answer, (tower / "phone/state").read_text(), asked.exists()

    dummy = answered()
    hosts.use_the_real_gateway()
    assert dummy == answered()


def test_a_vm_that_does_not_answer_is_said_as_by_the_real_one(hosts, tower):
    (tower / "web/home").rename(tower / "web/away")
    dummy = said(hosts, f"run {RUNNING} true")
    hosts.use_the_real_gateway()
    assert dummy == said(hosts, f"run {RUNNING} true")


@pytest.mark.parametrize("broken", [False, True])
def test_it_reports_as_the_real_one(hosts, tower, broken):
    (tower / "web/cores").write_text("3")
    if broken:
        (tower / "broken").touch()

    def reported() -> list[dict]:
        environment = {**os.environ, "SSH_ORIGINAL_COMMAND": "report"}
        program = [hosts.gateway("tower")]
        with subprocess.Popen(program, env=environment, stdout=subprocess.PIPE) as asked:
            lines = [json.loads(asked.stdout.readline()) for _ in range(2)]
            asked.kill()
        return lines

    dummy = reported()
    hosts.use_the_real_gateway()
    real = reported()
    for one, other in zip(dummy, real, strict=True):
        assert {name: type(value) for name, value in one.items()} == {
            name: type(value) for name, value in other.items()
        }
        assert once(one["problem"]) == once(other["problem"])
        assert (one["version"], one["cores"]) == (other["version"], other["cores"])
        # A VM's time is what the clock said, times its cores.
        for vm in (*one["vms"], *other["vms"]):
            if "cpu_time" in vm:
                vm["cpu_time"] = vm["cpu_time"] > 0
        assert one["vms"] == other["vms"]
    # Both count the host's time alike: from the dummy's report to the real one's it went on.
    for name in ("uptime", "cpu_total", "cpu_busy"):
        assert dummy[0][name] <= dummy[1][name] <= real[0][name] <= real[1][name]
