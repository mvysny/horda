"""Runs programs without making the window wait for them. Every callback is on GTK's main loop."""

import os
from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gio, GLib

_PIPES = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE


@dataclass(frozen=True)
class Answer:
    """What a program printed, and what went wrong, if anything.

    Both can be there: `find` lists what it can and complains about the rest.
    """

    output: bytes
    error: str | None


def ask(
    argv: list[str],
    on_answer: Callable[[Answer], None],
    stdin: GLib.Bytes | None = None,
    fine: tuple[int, ...] = (0,),
) -> None:
    """Runs a program to its end. An exit status outside `fine` is an error."""
    launcher = Gio.SubprocessLauncher.new(_PIPES)
    if stdin is not None:
        launcher.take_stdin_fd(_file_with(stdin))
    try:
        process = launcher.spawnv(argv)
    except GLib.Error as e:
        GLib.idle_add(on_answer, Answer(b"", e.message))
        return
    finally:
        launcher.close()
    _collect(process, argv[0], on_answer, fine, None)


def _file_with(content: GLib.Bytes) -> int:
    """An open file that exists only in memory.

    Not a pipe: if the program ends without reading it all, writing to that fails, and what the
    program said about the reason is lost.
    """
    fd = os.memfd_create("stdin")
    with open(fd, "wb", closefd=False) as file:
        file.write(content.get_data() or b"")
    os.lseek(fd, 0, os.SEEK_SET)
    return fd


def follow(
    argv: list[str], on_line: Callable[[str], None], on_end: Callable[[str], None]
) -> Callable[[], None]:
    """Runs a program that goes on printing lines. Returns what stops it.

    `on_end` gets the reason if it ends by itself; once stopped, nothing is called any more.
    """
    try:
        process = Gio.Subprocess.new(argv, _PIPES)
    except GLib.Error as e:
        source = GLib.idle_add(on_end, e.message)
        return lambda: GLib.source_remove(source)
    pipe = process.get_stdout_pipe()
    stopped = Gio.Cancellable()
    unfinished = b""

    # Not Gio.DataInputStream: in Python, its empty line and its end look the same.
    def read_next() -> None:
        pipe.read_bytes_async(65536, GLib.PRIORITY_DEFAULT, stopped, got_bytes)

    def got_bytes(pipe: Gio.InputStream, result: Gio.AsyncResult) -> None:
        nonlocal unfinished
        try:
            piece = pipe.read_bytes_finish(result).get_data()
        except GLib.Error as e:
            if not stopped.is_cancelled():
                on_end(e.message)
            return
        if not piece:
            _collect(process, argv[0], ended, (), stopped)
            return
        *lines, unfinished = (unfinished + piece).split(b"\n")
        for line in lines:
            if not stopped.is_cancelled():
                on_line(line.decode(errors="replace"))
        read_next()

    def ended(answer: Answer) -> None:
        on_end(answer.error or "")

    def stop() -> None:
        stopped.cancel()
        process.force_exit()

    read_next()
    return stop


def _collect(
    process: Gio.Subprocess,
    name: str,
    on_answer: Callable[[Answer], None],
    fine: tuple[int, ...],
    cancellable: Gio.Cancellable | None,
) -> None:
    def finished(process: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        try:
            _, output, complaints = process.communicate_finish(result)
        except GLib.Error as e:
            if cancellable is None or not cancellable.is_cancelled():
                on_answer(Answer(b"", e.message))
            return
        error = None
        if not process.get_if_exited() or process.get_exit_status() not in fine:
            said = (complaints.get_data() or b"").decode(errors="replace").replace("\r", "").strip()
            error = said or f"{name} ended unexpectedly"
        on_answer(Answer(output.get_data() or b"", error))

    process.communicate_async(None, cancellable, finished)
