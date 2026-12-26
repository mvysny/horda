"""Listens at a port of the client machine for one in a VM, and asks the Gateway for each
connection:

    python3 -I listen.py <port> <the command line of a `port` request…>

A program of its own, which horda.tunnel runs: what a page loads would otherwise go through the
window's main loop, a piece at a time. It prints `ready` once it listens, and again every few
seconds, which ends it once nobody reads that any more, as after a crash of Horda's.
"""

import asyncio
import json
import sys

ALIVE_SECONDS = 5
PIECE = 65536
LONGEST_LINE = 65536
"""Of the Gateway's own, the first of each connection."""


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Passes on what comes, and then that no more will."""
    try:
        while piece := await reader.read(PIECE):
            writer.write(piece)
            await writer.drain()
        if writer.can_write_eof():
            writer.write_eof()
    except OSError:
        writer.close()  # one side hung up, so hang up on the other


async def lets_in(reader: asyncio.StreamReader) -> bool:
    """Whether the Gateway's own line, which comes first, says that the VM was reached."""
    try:
        said = json.loads(await reader.readline())
    except ValueError:  # none, as ssh failed; or a longer one than any of the Gateway's
        return False
    return isinstance(said, dict) and said.get("ok") is True


async def main(port: int, argv: list[str]) -> None:
    async def connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        pipe = asyncio.subprocess.PIPE
        ssh = await asyncio.create_subprocess_exec(
            *argv, stdin=pipe, stdout=pipe, stderr=asyncio.subprocess.DEVNULL, limit=LONGEST_LINE
        )
        assert ssh.stdin is not None and ssh.stdout is not None
        try:
            if await lets_in(ssh.stdout):
                up = asyncio.create_task(pump(reader, ssh.stdin))
                await pump(ssh.stdout, writer)
                up.cancel()  # the VM's side has ended, and answers nothing more
        finally:
            writer.close()
            if ssh.returncode is None:
                ssh.kill()
            await ssh.wait()

    try:
        server = await asyncio.start_server(connected, "127.0.0.1", port)
    except OSError as e:
        sys.exit(f"Port {port} on this computer is taken: {e.strerror}")
    async with server:
        while True:
            print("ready", flush=True)
            await asyncio.sleep(ALIVE_SECONDS)


if __name__ == "__main__":
    try:
        asyncio.run(main(int(sys.argv[1]), sys.argv[2:]))
    except BrokenPipeError:
        sys.stderr.close()
        sys.exit(1)
