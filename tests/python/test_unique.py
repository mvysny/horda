import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from horda.unique import TOKEN, Unique
from tests.support.desktop import wait_until

CHECKOUT = Path(__file__).parents[2]


def start_again(app_id: str, token: str | None) -> subprocess.Popen[str]:
    """A second start, as a launcher makes it, with a token for its window or without. It runs
    beside the test: the first answers it from the main loop."""
    environment = {name: value for name, value in os.environ.items() if name != TOKEN}
    if token is not None:
        environment[TOKEN] = token
    code = f"from horda.unique import Unique\nsecond = Unique({app_id!r})\n"
    code += "assert second.remote\nsecond.ask_first()"
    return subprocess.Popen(
        [sys.executable, "-c", code],
        env=environment,
        cwd=CHECKOUT,
        stderr=subprocess.PIPE,
        text=True,
    )


@pytest.mark.parametrize("token", ["from-the-launcher", None], ids=["token", "none"])
def test_a_second_start_hands_its_token_to_the_first_and_ends(token):
    app_id = f"local.HordaTest.Unique.{'Token' if token else 'None'}"
    first = Unique(app_id)
    assert not first.remote
    asked: list[str] = []
    first.on_raise(asked.append)
    second = start_again(app_id, token)
    wait_until(lambda: second.poll() is not None and asked, 10)
    assert second.returncode == 0, second.stderr.read() if second.stderr else ""
    assert asked == [token or ""]


def test_the_socket_of_a_horda_that_crashed_answers_nobody_and_the_next_takes_it():
    app_id = "local.HordaTest.Unique.Crashed"
    left = socket.socket(socket.AF_UNIX)
    left.bind(os.path.join(os.environ["XDG_RUNTIME_DIR"], app_id))
    left.close()  # its file stays, as a Horda that crashed leaves it
    first = Unique(app_id)
    assert not first.remote
    asked: list[str] = []
    first.on_raise(asked.append)
    second = start_again(app_id, "after-the-crash")
    wait_until(lambda: second.poll() is not None and asked, 10)
    assert asked == ["after-the-crash"]


def test_a_start_while_the_first_makes_its_window_waits_for_it():
    """Rather than find nobody, and stay too."""
    app_id = "local.HordaTest.Unique.Together"
    first = Unique(app_id)
    assert not first.remote
    second = start_again(app_id, "meanwhile")
    time.sleep(1)  # the second waits for the first's lock meanwhile
    assert second.poll() is None
    asked: list[str] = []
    first.on_raise(asked.append)
    wait_until(lambda: second.poll() is not None and asked, 10)
    assert second.returncode == 0, second.stderr.read() if second.stderr else ""
    assert asked == ["meanwhile"]
