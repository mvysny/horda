"""The one that goes on printing: it has to end when Horda does."""

import os
import sys
from pathlib import Path

from horda import process
from tests.support.desktop import wait_until


def test_a_missing_program_is_an_answer():
    answers = []
    process.ask(["no-such-program"], answers.append)
    process.follow(["no-such-program"], answers.append, answers.append)
    assert answers == []
    wait_until(lambda: len(answers) == 2)
    # In either order: Qt's own loop and GLib's hear of the two in another.
    (answer,) = [each for each in answers if isinstance(each, process.Answer)]
    (said,) = [each for each in answers if isinstance(each, str)]
    assert "no-such-program" in answer.error and "no-such-program" in said
    assert answer.status is None


def test_a_killed_program_has_no_exit_status():
    answers = []
    process.ask(["sh", "-c", "kill -9 $$"], answers.append)
    wait_until(lambda: answers)
    assert answers == [process.Answer(b"", "sh ended unexpectedly", None)]


def test_a_program_need_not_read_its_input():
    # More than fits into a pipe, so that nothing depends on who is faster.
    text = b"a line\n" * 100_000
    answers = []
    process.ask(["cat"], answers.append, stdin=text)
    wait_until(lambda: answers)
    process.ask(["sh", "-c", "echo one; echo why >&2; exit 3"], answers.append, stdin=text)
    wait_until(lambda: len(answers) == 2)
    assert answers == [process.Answer(text, None, 0), process.Answer(b"one\n", "why", 3)]


def test_hands_on_what_it_said_though_its_status_is_fine():
    answers = []
    process.ask(["sh", "-c", "echo why >&2; exit 1"], answers.append, fine=(0, 1))
    wait_until(lambda: answers)
    assert answers == [process.Answer(b"", None, 1, "why")]


def test_says_why_it_ended():
    lines, ends = [], []
    process.follow(
        ["sh", "-c", "echo one; echo; echo two; echo why >&2"], lines.append, ends.append
    )
    wait_until(lambda: ends)
    assert (lines, ends) == (["one", "", "two"], ["why"])


def test_stopped_means_silent():
    lines, ends = [], []
    stop = process.follow(["sh", "-c", "echo one; exec sleep 9"], lines.append, ends.append)
    wait_until(lambda: lines)
    stop()
    done = []
    process.ask(["sleep", "0.2"], done.append)
    wait_until(lambda: done)
    assert (lines, ends) == (["one"], [])


def test_stops_a_program_that_prints_without_end(tmp_path):
    """As a VM could: Horda asks the running ones by itself, so nobody has to open anything."""
    answers, lines, ends = [], [], []
    endless = [f"echo $$ > {tmp_path}/{name}; exec cat /dev/zero" for name in ("ask", "follow")]
    process.ask(["sh", "-c", endless[0]], answers.append, most=2**20)
    process.follow(["sh", "-c", endless[1]], lines.append, ends.append, most=2**20)
    wait_until(lambda: answers and ends)
    assert answers == [process.Answer(b"", "sh printed more than 1 MiB, so Horda stopped it", None)]
    assert (lines, ends) == ([], ["sh printed a line of more than 1 MiB, so Horda stopped it"])
    for name in ("ask", "follow"):
        wait_until(
            lambda name=name: not Path("/proc", (tmp_path / name).read_text().strip()).exists()
        )


def test_keeps_the_end_of_what_a_program_says():
    answers = []
    says = "import sys; sys.stderr.write('x' * 1_000_000 + ' why'); sys.exit(1)"
    process.ask([sys.executable, "-c", says], answers.append)
    wait_until(lambda: answers)
    assert answers[0].error.endswith("x why") and len(answers[0].error) <= 65536


def test_a_program_gets_the_usual_signals_and_none_of_hordas_files():
    # Python ignores SIGPIPE and SIGXFSZ, which a program would inherit: then it would write on
    # to nobody, or past the largest file it may write.
    reader, writer = os.pipe()
    os.set_inheritable(writer, True)
    try:
        signals, files = [], []
        # Programs that change neither, as a shell may: bash ignores SIGQUIT.
        process.ask(["grep", "SigIgn", "/proc/self/status"], signals.append)
        process.ask(["ls", "/proc/self/fd"], files.append)
        wait_until(lambda: signals and files)
    finally:
        os.close(reader)
        os.close(writer)
    assert int(signals[0].output.split()[1], 16) == 0
    assert str(writer).encode() not in files[0].output.split()
