"""What ssh does with a control socket, for the fake ssh next to it.

`forward.py <socket> <command…>` is the connection: it runs the command and passes on what it
prints, and while it runs, it forwards the ports asked for through the socket. Killing it ends both,
as with ssh. `forward.py --ask <socket> 127.0.0.1:<port>:<host>:<port>` is `ssh -O forward -L …`.

It runs in the VM's home. The VM's file `ports/8080`, if there is one, has the port of this computer
that stands in for the VM's 8080, where the user may have a server of their own.
"""

import asyncio
import sys
from pathlib import Path

FAILED = "mux_client_forward: forwarding request failed: Port forwarding failed"


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while piece := await reader.read(65536):
            writer.write(piece)
            await writer.drain()
    except ConnectionError:
        pass  # one side hung up, so hang up on the other
    finally:
        writer.close()


async def listen(forward: str, servers: list[asyncio.Server]) -> str:
    """Starts forwarding a port; says why not, if it can't."""
    _, port, host, target = forward.split(":")
    stand_in = Path("..", "ports", target)
    if stand_in.exists():
        target = stand_in.read_text()

    async def connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            there = await asyncio.open_connection(host, int(target))
        except OSError:
            writer.close()
            return
        await asyncio.gather(pump(reader, there[1]), pump(there[0], writer))

    try:
        servers.append(await asyncio.start_server(connected, "127.0.0.1", int(port)))
    except OSError:
        return f"bind [127.0.0.1]:{port}: Address already in use"
    return "ok"


async def connection(control: str, *command: str) -> int:
    servers: list[asyncio.Server] = []

    async def asked(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        forward = (await reader.readline()).decode().strip()
        writer.write(f"{await listen(forward, servers)}\n".encode())
        await writer.drain()
        writer.close()

    await asyncio.start_unix_server(asked, control)
    # Passed on rather than inherited, so that killing this ends the output, as with ssh.
    process = await asyncio.create_subprocess_exec(*command, stdout=asyncio.subprocess.PIPE)
    assert process.stdout is not None
    while piece := await process.stdout.read(65536):
        sys.stdout.buffer.write(piece)
        sys.stdout.buffer.flush()
    return await process.wait()


async def ask(control: str, forward: str) -> int:
    try:
        reader, writer = await asyncio.open_unix_connection(control)
    except OSError as e:
        print(f"Control socket connect({control}): {e.strerror}", file=sys.stderr)
        return 255
    writer.write(f"{forward}\n".encode())
    answer = (await reader.readline()).decode().strip()
    if answer == "ok":
        return 0
    print(f"{answer}\n{FAILED}", file=sys.stderr)
    return 255


if sys.argv[1] == "--ask":
    sys.exit(asyncio.run(ask(*sys.argv[2:])))
sys.exit(asyncio.run(connection(*sys.argv[1:])))
