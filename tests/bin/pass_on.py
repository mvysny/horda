"""What `ssh -W <host>:<port>` does, for the fake ssh next to it: `pass_on.py <host>:<port>`.

It runs in the VM's home. The VM's file `ports/8080`, if there is one, has the port of this computer
that stands in for the VM's 8080, where the user may have a server of their own.
"""

import os
import socket
import sys
import threading
from pathlib import Path


def main(target: str) -> int:
    host, _, port = target.rpartition(":")
    stand_in = Path("..", "ports", port)
    try:
        number = int(stand_in.read_text() if stand_in.exists() else port)
        there = socket.create_connection((host, number))
    except OSError:
        print("channel 0: open failed: connect failed: Connection refused", file=sys.stderr)
        return 255

    def up() -> None:
        try:
            while piece := os.read(0, 65536):
                there.sendall(piece)
            there.shutdown(socket.SHUT_WR)
        except OSError:
            pass  # it hung up, which the other direction sees

    threading.Thread(target=up, daemon=True).start()
    try:
        while piece := there.recv(65536):
            sys.stdout.buffer.write(piece)
            sys.stdout.buffer.flush()
    except OSError:
        return 255
    return 0


# Not sys.exit, which would wait for what still reads stdin.
os._exit(main(sys.argv[1]))
