"""An ssh to a VM that forwards a port of this computer to one in the VM, until it ends."""

from collections.abc import Callable
from pathlib import Path

from horda import process, ssh
from horda.boxes import VM


def dig(
    vm: VM,
    route: ssh.Route,
    control: Path,
    port: int,
    target: str,
    on_ready: Callable[[int], None],
    on_end: Callable[[str], None],
) -> Callable[[], None]:
    """Connects to the VM and forwards `port` on this computer to `target`, `host:port` as the VM
    reaches it. Calls `on_ready` with the port once ssh has it; `on_end` with why not, or later with
    why it ended. Returns what ends it, after which nothing is called any more.

    The port goes through the connection's own `control` socket, gone once the port is added, so
    nothing else uses the connection; see D_own_forward. Raises OSError if its folder can't be made.
    """
    control.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    control.unlink(missing_ok=True)  # left behind by an ssh that was killed
    ended = forwarding = False
    stop_ssh: Callable[[], None] | None = None

    def got_line(line: str) -> None:
        """ssh runs the command once it has connected, and from then on it can forward the port."""
        nonlocal forwarding
        if line == "ready" and not forwarding:
            forwarding = True
            process.ask(ssh.forward(str(control), f"127.0.0.1:{port}:{target}"), forwarded)

    def forwarded(answer: process.Answer) -> None:
        """Once ssh has the port, it is ours and not another program's; see D_own_forward."""
        if ended:
            return
        control.unlink(missing_ok=True)
        if answer.error is not None:
            stop()
            on_end(f"Port {port} on this computer is taken: {answer.error}")
            return
        on_ready(port)

    def lost(reason: str) -> None:
        nonlocal ended
        ended = True  # and an answer of `forwarded` still on its way is dropped
        on_end(reason or "the connection ended")

    def stop() -> None:
        nonlocal ended
        ended = True
        if stop_ssh is not None:
            stop_ssh()

    # The loop ends when its output has nowhere to go any more.
    command = ssh.in_sh("while echo ready; do sleep 5; done")
    stop_ssh = process.follow(ssh.in_vm(vm, route, command, str(control)), got_line, lost)
    return stop
