"""What the worker's thread tells comes on the main thread."""

import gc
import threading

from horda.worker import Worker
from tests.support.desktop import wait_until


def test_tells_on_the_main_thread_and_ends_there_too_once_it_is_gone():
    worker, told = Worker(), []
    worker.do(lambda: None, lambda _: told.append(threading.current_thread()), told.append)
    wait_until(lambda: told)
    worker.end(lambda: told.append(threading.current_thread()))
    del worker
    gc.collect()
    wait_until(lambda: len(told) == 2)
    assert told == [threading.main_thread()] * 2
