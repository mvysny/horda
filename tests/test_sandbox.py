import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from horda import sandbox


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
    assert missing.startswith("shares Horda's user, PID and network namespaces")
    # Behind seccomp's filters only in a container that has them, as Docker's and podman's do,
    # and then the process beside has them too.
    filtered = "\nSeccomp:\t2\n" in Path("/proc/self/status").read_text()
    assert missing.endswith(" and has no seccomp filters") != filtered


def test_a_process_that_is_gone_can_not_be_looked_into(checking):
    with subprocess.Popen(["true"]) as gone:
        gone.wait()
    assert sandbox.problem(gone.pid) == "can't be looked into: No such file or directory"


def test_with_the_check_off_nothing_is_missing(beside):
    assert sandbox.problem(beside) is None
