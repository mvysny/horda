"""Runs the Kotlin prototype on the tests' headless mutter, with real keys, and asks it for what it
shows: a line in /tmp/command each time, as Main.kt reads them. Runs in try.sh's container."""

import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication

sys.dont_write_bytecode = True
sys.path.insert(0, "/tests")
from desktop import Desktop  # noqa: E402

LOG = Path("/out/app.log")
JAVA = ["java", "--enable-native-access=ALL-UNNAMED"]
CLASSPATH = "target/classes:target/lib/*:/qtjambi/*"


def say(line: str, wait: float = 1.0) -> None:
    """Has the prototype do `line`, and gives it `wait` seconds for it."""
    command = Path("/tmp/command")
    new = command.with_suffix(".new")
    new.write_text(line)
    new.rename(command)
    end = time.monotonic() + 15
    while command.exists() and app.poll() is None and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(wait)


def type_line(text: str) -> None:
    desktop.type(text)
    desktop.press("Enter")
    time.sleep(1)


desktop = Desktop()
qt = QCoreApplication([])  # what waits in Desktop needs one
os.environ.update(SHELL="/bin/bash", QT_FORCE_STDERR_LOGGING="1")
with LOG.open("wb") as log:
    app = subprocess.Popen([*JAVA, "-cp", CLASSPATH, "MainKt"], stdout=log, stderr=log)
time.sleep(25)  # the pages load

say("size")
say("focus")
type_line("echo real keys $((6*7))")
say("send printf '\\e]0;a title\\a'; ls --color /usr | head -5")
say("feed")
say("text")
say("fedtext")
say("shot /out/terminals.png")
say("open", 3)
say("throw")
say("gc")
say("send echo after an exception and the garbage collector")
say("text")
say("filter")
say("focuspage")
desktop.press("PageDown")
time.sleep(2)
say("events")
say("shot /out/page.png")
memory = Path(f"/proc/{app.pid}/status").read_text().splitlines()
print(*(line for line in memory if line.startswith("VmRSS")))
say("quit", 4)
if app.poll() is None:
    app.kill()
print("exit code:", app.wait())
print(*(line for line in LOG.read_text().splitlines() if line.startswith("APP")), sep="\n")
desktop.stop()
