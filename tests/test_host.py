"""Horda loaded as on a Mac, on Linux: see D_host."""

import subprocess
import sys
from pathlib import Path

CHECKOUT = Path(__file__).resolve().parent.parent

AS_ON_A_MAC = """
import sys
import PySide6.QtWebEngineWidgets  # before the change: Qt's own may ask which system it is on
sys.platform = "darwin"
sys.modules["jeepney"] = None  # a Mac has none
import horda.__main__
from horda.host import HOST
print(type(HOST).__name__)
"""


def test_a_mac_loads_nothing_that_linux_alone_has():
    """mypy, as tests/check runs it as on a Mac, finds a call that only Linux has; this finds a
    module that only Linux has, such as jeepney, loaded with the window."""
    loaded = subprocess.run(
        [sys.executable, "-c", AS_ON_A_MAC], cwd=CHECKOUT, capture_output=True, text=True
    )
    assert loaded.returncode == 0, loaded.stderr
    assert loaded.stdout.strip() == "Mac"
