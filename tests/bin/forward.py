"""What `ssh -L 127.0.0.1:<port>:<host>:<port> … <command>` does, for the fake ssh next to it."""

import asyncio
import sys


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while piece := await reader.read(65536):
            writer.write(piece)
            await writer.drain()
    except ConnectionError:
        pass  # one side hung up, so hang up on the other
    finally:
        writer.close()


async def main(forward: str, *command: str) -> int:
    _, port, host, target = forward.split(":")

    async def connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            there = await asyncio.open_connection(host, int(target))
        except OSError:
            writer.close()
            return
        await asyncio.gather(pump(reader, there[1]), pump(there[0], writer))

    try:
        await asyncio.start_server(connected, "127.0.0.1", int(port))
    except OSError:
        print(f"bind [127.0.0.1]:{port}: Address already in use", file=sys.stderr)
        return 255
    # Passed on rather than inherited, so that killing this ends the output, as with ssh.
    process = await asyncio.create_subprocess_exec(*command, stdout=asyncio.subprocess.PIPE)
    assert process.stdout is not None
    while piece := await process.stdout.read(65536):
        sys.stdout.buffer.write(piece)
        sys.stdout.buffer.flush()
    return await process.wait()


sys.exit(asyncio.run(main(*sys.argv[1:])))
