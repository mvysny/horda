"""Runs commands in the VMs through the system's own ssh, so ~/.ssh/config applies."""

from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gio

from horda.config import VM


@dataclass(frozen=True)
class Answer:
    """What a command in a VM printed, and what went wrong, if anything.

    Both can be there: `find` lists what it can and complains about the rest.
    """

    output: bytes
    error: str | None


def argv(vm: VM, command: str) -> list[str]:
    """The ssh call. The VM's login shell runs `command`, so never build one from a VM's data."""
    # BatchMode: there is no terminal to ask for a password on, so fail instead of hanging.
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "--", vm.ssh, command]


def ask(vm: VM, command: str, on_answer: Callable[[Answer], None]) -> None:
    """Runs `command` in the VM and returns at once; `on_answer` is called on GTK's main loop."""
    pipes = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
    process = Gio.Subprocess.new(argv(vm, command), pipes)

    def finished(process: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        _, output, complaints = process.communicate_finish(result)
        error = None
        if not process.get_successful():
            error = complaints.get_data().decode(errors="replace").strip() or "ssh failed"
        on_answer(Answer(output.get_data() or b"", error))

    process.communicate_async(None, None, finished)
