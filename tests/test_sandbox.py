import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from horda import flatpak, sandbox


@pytest.fixture
def checking(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check on, which every other test has off, see conftest."""
    monkeypatch.delenv(sandbox.SKIP)


@pytest.fixture
def beside() -> Iterator[int]:
    """A process beside the test's, in its namespaces and behind its filters, if any: its pid."""
    with subprocess.Popen(["sleep", "60"]) as child:
        yield child.pid
        child.kill()


def test_a_process_in_horda_s_namespaces_lacks_them(checking, beside):
    missing = sandbox.problem(beside)
    assert missing is not None
    assert missing.lacks.startswith("shares Horda's user, PID and network namespaces")
    # Behind seccomp's filters only in a container that has them, as Docker's and podman's do,
    # and then the process beside has them too.
    filtered = "\nSeccomp:\t2\n" in Path("/proc/self/status").read_text()
    assert missing.lacks.endswith(" and has no seccomp filters") != filtered


def test_a_process_that_is_gone_can_not_be_looked_into(checking):
    with subprocess.Popen(["true"]) as gone:
        gone.wait()
    missing = sandbox.problem(gone.pid)
    assert missing is not None
    assert missing.lacks == "can't be looked into: No such file or directory"


def test_with_the_check_off_nothing_is_missing(beside):
    assert sandbox.problem(beside) is None


def test_in_a_flatpak_a_process_beside_horda_lacks_what_flatpak_gives_a_page(
    checking, beside, monkeypatch
):
    """Its filters are Horda's own, however many, so it has none of its own."""
    monkeypatch.setattr(flatpak, "ID", "io.github.mvysny.Horda")
    missing = sandbox.problem(beside)
    assert missing is not None and not missing.known
    assert missing.lacks == (
        "shares Horda's file, PID and network namespaces and has no seccomp filters of its own"
    )


def test_in_a_flatpak_only_the_network_is_a_known_gap():
    network = sandbox.judged(["network"], True, inside=True)
    assert network is not None and network.known
    assert "README" not in network.means
    for shared, filtered in ((["file", "network"], True), (["network"], False), (["PID"], True)):
        more = sandbox.judged(shared, filtered, inside=True)
        assert more is not None and not more.known
    assert sandbox.judged([], True, inside=True) is None
    outside = sandbox.judged(["network"], True, inside=False)
    assert outside is not None and not outside.known
