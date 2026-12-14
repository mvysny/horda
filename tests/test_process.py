"""The one that goes on printing: it has to end when Horda does."""

import subprocess
import sys

from gi.repository import GLib

from horda import process
from horda.boxes import LOCAL, REPORT_COMMAND, parse_report
from horda.ssh import on_box
from tests.desktop import wait_until


def test_a_missing_program_is_an_answer():
    answers = []
    process.ask(["no-such-program"], answers.append)
    process.follow(["no-such-program"], answers.append, answers.append)
    assert answers == []
    wait_until(lambda: len(answers) == 2)
    assert "no-such-program" in answers[0].error and "no-such-program" in answers[1]


def test_a_program_need_not_read_its_input():
    # More than fits into a pipe, so that nothing depends on who is faster.
    text = b"a line\n" * 100_000
    answers = []
    process.ask(["cat"], answers.append, stdin=GLib.Bytes.new(text))
    wait_until(lambda: answers)
    process.ask(
        ["sh", "-c", "echo one; echo why >&2; exit 3"], answers.append, stdin=GLib.Bytes.new(text)
    )
    wait_until(lambda: len(answers) == 2)
    assert answers == [process.Answer(text, None), process.Answer(b"one\n", "why")]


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


def test_this_computer_reports_until_nobody_listens():
    # As Python does to its children's children when Horda is killed: a write fails, no signal.
    ignoring = "import signal, os, sys; signal.signal(signal.SIGPIPE, signal.SIG_IGN); "
    argv = [sys.executable, "-c", f"{ignoring}os.execvp(sys.argv[1], sys.argv[1:])"]
    box = subprocess.Popen(
        [*argv, *on_box(LOCAL, REPORT_COMMAND)],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )  # fmt: skip
    assert box.stdout.readline() == "report\n"
    lines = list(iter(box.stdout.readline, "end\n"))
    assert parse_report(LOCAL, lines).memory_used > 0
    box.stdout.close()
    box.wait(timeout=10)
