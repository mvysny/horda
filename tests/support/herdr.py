"""The real herdr-core in the tests: only where one is installed, as in CI, which gets it by its
hash. See "herdr-core" in design/testing.md."""

import os

import pytest

from tests.support.hosts import HERDR_CORE

REQUIRED = "HORDA_TESTS_NEED_HERDR_CORE"
"""Set where its absence is a mistake, as in CI: a skipped test would hide it."""

if HERDR_CORE is None and os.environ.get(REQUIRED):
    raise RuntimeError(f"{REQUIRED} is set, and there is no herdr-core on the PATH")

needs_herdr = pytest.mark.skipif(HERDR_CORE is None, reason="no herdr-core here")
