import os
import subprocess
import sys
from pathlib import Path

import pytest

from horda.unique import TOKEN, Unique
from tests.desktop import wait_until

CHECKOUT = Path(__file__).parent.parent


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
