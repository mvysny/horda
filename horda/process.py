"""Runs programs without making the window wait for them. Every callback is on the main loop,
GLib's, which on Linux is Qt's too, see horda.__main__.check_loop.

What a program prints is read in pieces, and only up to a limit: a VM can answer without end.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Gio, GLib

_PIPES = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
_PIECE = 65536

MOST_BYTES = 2**20
"""What a program may print unless the caller allows more; for `follow`, the longest line."""

_COMPLAINTS = 65536
"""What is kept of what a program says on stderr: the end, which says why it ended."""


@dataclass(frozen=True)
class Answer:
    """What a program printed, what went wrong, if anything, and how it ended.

    Both can be there: `find` lists what it can and complains about the rest.
    """

    output: bytes
    error: str | None
    status: int | None
    """The exit status; None if the program didn't start, was stopped or was killed."""


def ask(
    argv: list[str],
    on_answer: Callable[[Answer], None],
    stdin: GLib.Bytes | None = None,
    fine: tuple[int, ...] = (0,),
    most: int = MOST_BYTES,
) -> None:
    """Runs a program to its end. An exit status outside `fine` is an error.

    So is printing more than `most` bytes: the program is stopped then, and its output dropped.
    """
    launcher = Gio.SubprocessLauncher.new(_PIPES)
    if stdin is not None:
        launcher.take_stdin_fd(_file_with(stdin))
    try:
        process = launcher.spawnv(argv)
    except GLib.Error as e:
        GLib.idle_add(on_answer, Answer(b"", e.message, None))
        return
    finally:
        launcher.close()
    output = bytearray()

    def printed(piece: bytes) -> bool:
        output.extend(piece)
        return len(output) <= most

    def ended(error: str | None, status: int | None) -> None:
        on_answer(Answer(bytes(output) if len(output) <= most else b"", error, status))

    too_much = f"{argv[0]} printed more than {_size(most)}, so Horda stopped it"
    _read(process, argv[0], printed, ended, fine, too_much, Gio.Cancellable())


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
    argv: list[str],
    on_line: Callable[[str], None],
    on_end: Callable[[str], None],
    most: int = MOST_BYTES,
) -> Callable[[], None]:
    """Runs a program that goes on printing lines. Returns what stops it.

    `on_end` gets the reason if it ends by itself, or if a line is longer than `most` bytes, which
    stops it too; once stopped, nothing is called any more.
    """
    try:
        process = Gio.Subprocess.new(argv, _PIPES)
    except GLib.Error as e:
        source = GLib.idle_add(on_end, e.message)
        return lambda: GLib.source_remove(source)
    stopped = Gio.Cancellable()
    unfinished = bytearray()

    # Not Gio.DataInputStream: in Python, its empty line and its end look the same. Only the new
    # piece is searched for line ends, so a line that comes a byte at a time costs no more than one
    # that comes at once.
    def printed(piece: bytes) -> bool:
        *ends, rest = piece.split(b"\n")
        for end in ends:
            unfinished.extend(end)
            line = unfinished.decode(errors="replace")
            unfinished.clear()
            if not stopped.is_cancelled():
                on_line(line)
        unfinished.extend(rest)
        return len(unfinished) <= most

    def ended(error: str | None, status: int | None) -> None:
        on_end(error or "")

    too_much = f"{argv[0]} printed a line of more than {_size(most)}, so Horda stopped it"
    _read(process, argv[0], printed, ended, (), too_much, stopped)

    def stop() -> None:
        stopped.cancel()
        process.force_exit()

    return stop


def _read(
    process: Gio.Subprocess,
    name: str,
    on_output: Callable[[bytes], bool],
    on_end: Callable[[str | None, int | None], None],
    fine: tuple[int, ...],
    too_much: str,
    stopped: Gio.Cancellable,
) -> None:
    """Hands what the program prints to `on_output`, a piece at a time, for as long as that says
    it isn't too much. Then calls `on_end` once, with what went wrong, if anything, and the exit
    status if it ended by itself.

    Nothing is called once `stopped` is cancelled. Of stderr only the end is kept.
    """
    complaints = bytearray()
    open_pipes = 2

    def end(error: str | None, status: int | None = None) -> None:
        if not stopped.is_cancelled():
            stopped.cancel()  # and with it the reading of the other pipe
            on_end(error, status)

    def printed(piece: bytes) -> bool:
        if on_output(piece):
            return True
        process.force_exit()
        end(too_much)
        return False

    def said(piece: bytes) -> bool:
        complaints.extend(piece)
        del complaints[:-_COMPLAINTS]
        return True

    def read(pipe: Gio.InputStream, on_piece: Callable[[bytes], bool]) -> None:
        def got(pipe: Gio.InputStream, result: Gio.AsyncResult) -> None:
            nonlocal open_pipes
            try:
                piece = pipe.read_bytes_finish(result).get_data()
            except GLib.Error as e:
                if not stopped.is_cancelled():
                    process.force_exit()
                    end(e.message)
                return
            if stopped.is_cancelled():
                return
            if piece:
                if on_piece(piece) and not stopped.is_cancelled():
                    read(pipe, on_piece)
                return
            open_pipes -= 1
            if open_pipes == 0:
                process.wait_async(stopped, waited)

        pipe.read_bytes_async(_PIECE, GLib.PRIORITY_DEFAULT, stopped, got)

    def waited(process: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        try:
            process.wait_finish(result)
        except GLib.Error as e:
            if not stopped.is_cancelled():
                end(e.message)
            return
        status = process.get_exit_status() if process.get_if_exited() else None
        if status in fine:
            end(None, status)
        else:
            said = complaints.decode(errors="replace").replace("\r", "").strip()
            end(said or f"{name} ended unexpectedly", status)

    read(process.get_stdout_pipe(), printed)
    read(process.get_stderr_pipe(), said)


def _size(count: int) -> str:
    return f"{count // 2**20} MiB" if count >= 2**20 else f"{count // 1024} KiB"
