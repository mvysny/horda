"""Calls for later: never at once, not at all once stopped, and on the main thread from another."""

import threading
import time

from horda import later
from tests.desktop import wait_until


def test_soon_is_never_at_once_and_keeps_the_order():
    calls = []
    later.soon(lambda: calls.append(1))
    later.soon(lambda: calls.append(2))
    assert calls == []
    wait_until(lambda: len(calls) == 2)
    assert calls == [1, 2]


def test_what_is_stopped_is_never_called():
    calls = []
    later.soon(lambda: calls.append("soon"))()
    later.after(1, lambda: calls.append("after"))()
    later.soon(lambda: calls.append("other"))
    wait_until(lambda: calls)
    end = time.monotonic() + 2.5
    wait_until(lambda: time.monotonic() > end, 5)
    assert calls == ["other"]


def test_after_waits_its_seconds():
    calls = []
    start = time.monotonic()
    later.after(1, lambda: calls.append(time.monotonic() - start))
    wait_until(lambda: calls, 5)
    assert 0.5 < calls[0] < 2.5  # a whole second, give or take one: Qt's VeryCoarseTimer


def test_a_call_from_a_thread_comes_on_the_main_thread():
    threads = []

    def post() -> None:
        later.from_thread(lambda: threads.append(threading.current_thread()))

    thread = threading.Thread(target=post)
    thread.start()
    thread.join()
    wait_until(lambda: threads)
    assert threads == [threading.main_thread()]
