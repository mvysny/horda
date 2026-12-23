"""Runs programs without making the window wait for them, through QProcess. Every callback is on
Qt's main loop, and never before `ask` or `follow` returned.

What a program prints is read in pieces, and only up to a limit: a VM can answer without end.
"""

import atexit
import tempfile
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QProcess, QStandardPaths, QTimer

MOST_BYTES = 2**20
"""What a program may print unless the caller allows more; for `follow`, the longest line."""

_COMPLAINTS = 65536
"""What is kept of what a program says on stderr: the end, which says why it ended."""

# The child gets the signals' usual handling, where Python ignores SIGPIPE, and none of Horda's
# open files.
_CHILD = (
    QProcess.UnixProcessFlag.ResetSignalHandlers | QProcess.UnixProcessFlag.CloseFileDescriptors
)

_running: set[QProcess] = set()
"""Each QProcess until its program ended: one that nothing holds is collected, and its program is
killed and waited for, with the window waiting too."""


@atexit.register
def _end() -> None:
    """At Horda's end, kills what still runs, without a word: else each is killed as Python takes
    its QProcess away, which calls back into what is half gone."""
    for process in _running:
        process.blockSignals(True)
        process.kill()
        process.waitForFinished(1000)
    _running.clear()


@dataclass(frozen=True)
class Answer:
    """What a program printed, what went wrong, if anything, and how it ended.

    Both can be there: `find` lists what it can and complains about the rest.
    """

    output: bytes
    error: str | None
    status: int | None
    """The exit status; None if the program didn't start, was stopped or was killed."""
    complaints: str = ""
    """What it said on stderr though its status was fine; else that is in `error`."""


def ask(
    argv: list[str],
    on_answer: Callable[[Answer], None],
    stdin: bytes | None = None,
    fine: tuple[int, ...] = (0,),
    most: int = MOST_BYTES,
) -> None:
    """Runs a program to its end. An exit status outside `fine` is an error.

    So is printing more than `most` bytes: the program is stopped then, and its output dropped.
    """
    output = bytearray()

    def printed(piece: bytes) -> bool:
        output.extend(piece)
        return len(output) <= most

    def ended(error: str | None, status: int | None, complaints: str) -> None:
        printed_all = bytes(output) if len(output) <= most else b""
        on_answer(Answer(printed_all, error, status, complaints))

    too_much = f"{argv[0]} printed more than {_size(most)}, so Horda stopped it"
    _run(argv, stdin, printed, ended, fine, too_much)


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
    unfinished = bytearray()
    stopped = False

    # Only the new piece is searched for line ends, so a line that comes a byte at a time costs no
    # more than one that comes at once.
    def printed(piece: bytes) -> bool:
        *ends, rest = piece.split(b"\n")
        for end in ends:
            unfinished.extend(end)
            line = unfinished.decode(errors="replace")
            unfinished.clear()
            if not stopped:
                on_line(line)
        unfinished.extend(rest)
        return len(unfinished) <= most

    def ended(error: str | None, status: int | None, complaints: str) -> None:
        on_end(error or "")

    too_much = f"{argv[0]} printed a line of more than {_size(most)}, so Horda stopped it"
    stop_program = _run(argv, None, printed, ended, (), too_much)

    def stop() -> None:
        nonlocal stopped
        stopped = True  # on_line may stop it, with more lines of the piece to go
        stop_program()

    return stop


def _run(
    argv: list[str],
    stdin: bytes | None,
    on_output: Callable[[bytes], bool],
    on_end: Callable[[str | None, int | None, str], None],
    fine: tuple[int, ...],
    too_much: str,
) -> Callable[[], None]:
    """Starts the program, and hands what it prints to `on_output`, a piece at a time, for as long
    as that says it isn't too much. Then calls `on_end` once, with what went wrong, if anything,
    the exit status if it ended by itself, and what it said on stderr if that status is fine.
    Returns what stops it, after which nothing is called. Of stderr only the end is kept."""
    process = QProcess()
    process.setProgram(argv[0])
    process.setArguments(argv[1:])
    process.setUnixProcessParameters(_CHILD)
    complaints = bytearray()
    over = False

    def end(error: str | None, status: int | None = None, said: str = "") -> None:
        nonlocal over
        if not over:
            over = True
            on_end(error, status, said)

    def printed() -> None:
        piece = bytes(process.readAllStandardOutput().data())
        if piece and not over and not on_output(piece):
            process.kill()
            end(too_much)

    def said() -> None:
        complaints.extend(process.readAllStandardError().data())
        del complaints[:-_COMPLAINTS]

    def finished(code: int, how: QProcess.ExitStatus) -> None:
        printed()
        said()
        _forget(process)
        status = code if how == QProcess.ExitStatus.NormalExit else None
        why = complaints.decode(errors="replace").replace("\r", "").strip()
        if status in fine:
            end(None, status, why)
        else:
            end(why or f"{argv[0]} ended unexpectedly", status)

    def failed(error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            reason = f"{argv[0]} didn't start: {process.errorString()}"
            _forget(process)
            QTimer.singleShot(0, lambda: end(reason))  # Qt may say so before start() returns
        elif error != QProcess.ProcessError.Crashed:  # finished() comes for a crash
            process.kill()
            end(process.errorString())

    def stop() -> None:
        nonlocal over
        over = True
        if process in _running:
            process.kill()

    process.readyReadStandardOutput.connect(printed)
    process.readyReadStandardError.connect(said)
    process.finished.connect(finished)
    process.errorOccurred.connect(failed)
    _running.add(process)
    if stdin is None:
        process.setStandardInputFile(QProcess.nullDevice())
        process.start()
    else:
        # Not a pipe; gone once start() returned, as Qt opened it (D_qt_not_glib, R_qt_process).
        runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
        with tempfile.NamedTemporaryFile(dir=runtime or None, prefix="horda-stdin-") as file:
            file.write(stdin)
            file.flush()
            process.setStandardInputFile(file.name)
            process.start()
    return stop


def _forget(process: QProcess) -> None:
    if process in _running:
        _running.discard(process)
        process.deleteLater()


def _size(count: int) -> str:
    return f"{count // 2**20} MiB" if count >= 2**20 else f"{count // 1024} KiB"
