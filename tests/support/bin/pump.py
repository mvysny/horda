"""`pump.py <command…>` runs the command and passes on what it prints, for the fake ssh next to it:
killed, it lets go of its output at once, whatever the command does, as with the real ssh."""

import os
import selectors
import subprocess
import sys

with subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as running:
    assert running.stdout is not None and running.stderr is not None
    with selectors.DefaultSelector() as ends:
        ends.register(running.stdout, selectors.EVENT_READ, 1)
        ends.register(running.stderr, selectors.EVENT_READ, 2)
        while ends.get_map():
            for end, _ in ends.select():
                if piece := os.read(end.fd, 65536):
                    os.write(end.data, piece)
                else:
                    ends.unregister(end.fileobj)
sys.exit(running.returncode)
