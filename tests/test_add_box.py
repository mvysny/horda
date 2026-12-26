"""Adding a box, whose sshd is real and runs the real Gateway: gateway/tests has what that does."""

import stat
import subprocess
from collections.abc import Iterator

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QAbstractButton, QLineEdit

from horda import state
from horda.boxes import at
from horda.gateway import BoxKey, GatewayError, Keys, parse
from horda.ui.add_box import AddBox
from tests.desktop import wait_until
from tests.gateways import GatewayBox
from tests.window import focus, labels, labels_in, new_box, pick, widgets

OTHER = "256 SHA256:47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU root@other (ED25519)"


@pytest.fixture
def tower(boxes) -> Iterator[GatewayBox]:
    made = GatewayBox(boxes)
    yield made
    made.stop()


def ask_for(window, desktop, host) -> AddBox:
    """Types the host as a new box, and waits for the dialog to say what answers there."""
    new_box(window).setFocus()
    desktop.type(host)
    desktop.press("Enter")
    wait_until(lambda: window.findChildren(AddBox))
    dialog = window.findChildren(AddBox)[0]
    wait_until(lambda: button(dialog).isEnabled() and command(dialog))
    wait_until(lambda: QGuiApplication.focusWindow() is dialog.windowHandle())
    return dialog


def said(dialog) -> str:
    return "\n".join(labels_in(dialog))


def button(dialog) -> QAbstractButton:
    """The one that goes on."""
    texts = ("It is the same", "Try again")
    return next(w for w in dialog.findChildren(QAbstractButton) if w.text() in texts)


def command(dialog) -> str:
    """What the user is to run on the box."""
    return next(w.text() for w in dialog.findChildren(QLineEdit) if w.isReadOnly())


def public_key(dialog) -> str:
    return command(dialog).split("'")[1]


def say_same(dialog, desktop) -> None:
    """Presses the button, which Enter doesn't until something is pasted."""
    button(dialog).setFocus()
    wait_until(button(dialog).hasFocus)
    desktop.press(" ")


def closed(window) -> bool:
    return not any(isinstance(w, AddBox) for w in widgets(window))


def test_a_box_is_added_once_its_key_is_the_same_and_its_gateway_answers(
    tower, open_window, desktop, state_path
):
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    # As the setup prints it, but for the words around it.
    assert tower.fingerprint.split()[1] in said(dialog)
    assert command(dialog).startswith("sudo ./setup ")
    tower.set_up(public_key(dialog))
    assert tower.logins() == 0  # nobody said yet whose key that is
    desktop.press("Enter")
    desktop_waits(0.5)
    assert tower.logins() == 0 and not closed(window)
    say_same(dialog, desktop)
    wait_until(lambda: closed(window), 10)
    assert state.read(state_path).boxes == [at(tower.host)]
    wait_until(lambda: f"127.0.0.1:{tower.port}" in labels(window))
    known = (state_path.parent / "known_boxes").read_text().split()
    assert known[0] == tower.host and BoxKey(known[1], known[2]).is_said_by(tower.fingerprint)
    assert stat.S_IMODE((state_path.parent / "id_ed25519").stat().st_mode) == 0o600
    # Forgotten, so is its key.
    pick(window, desktop, f"More for {tower.host}", f"Forget {tower.host}")
    wait_until(lambda: state.read(state_path).boxes == [])
    assert (state_path.parent / "known_boxes").read_text() == ""


def test_what_the_setup_printed_is_compared_if_it_is_pasted(
    tower, open_window, desktop, state_path
):
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    tower.set_up(public_key(dialog))
    pasted = focus()
    assert isinstance(pasted, QLineEdit)
    for text, problem in ((OTHER, "That is another key"), ("yes", "That is no fingerprint")):
        pasted.setText(text)
        desktop.press("Enter")
        wait_until(lambda problem=problem: problem in said(dialog))
    assert tower.logins() == 0
    assert not (state_path.parent / "known_boxes").exists()
    pasted.setText(tower.fingerprint)
    desktop.press("Enter")
    wait_until(lambda: closed(window), 10)
    assert state.read(state_path).boxes == [at(tower.host)]


def test_a_box_that_is_not_set_up_yet_is_tried_again_only_when_asked(
    tower, open_window, desktop, state_path
):
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    say_same(dialog, desktop)
    wait_until(lambda: "doesn't let Horda in: the Gateway's setup has to run" in said(dialog), 10)
    assert button(dialog).text() == "Try again"
    wait_until(lambda: tower.logins() == 1)  # sshd logs it a moment after Horda saw it refused
    desktop_waits(1.5)
    assert tower.logins() == 1
    tower.set_up(public_key(dialog))
    desktop.press("Enter")
    wait_until(lambda: closed(window), 10)
    assert state.read(state_path).boxes == [at(tower.host)]


def desktop_waits(seconds) -> None:
    """Lets the window go on for a while in which nothing is to happen."""
    with pytest.raises(AssertionError):
        wait_until(lambda: False, seconds)


def test_cancelled_it_forgets_the_boxs_key(tower, open_window, desktop, state_path):
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    say_same(dialog, desktop)
    wait_until(lambda: "doesn't let Horda in" in said(dialog), 10)
    assert (state_path.parent / "known_boxes").read_text() != ""
    desktop.press("Escape")
    wait_until(lambda: closed(window))
    assert (state_path.parent / "known_boxes").read_text() == ""
    assert state.read(state_path).boxes == []


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ('{"version": 2, "vms": []}', "speaks version 2 and this Horda version 1: Horda needs an"),
        ('{"version": 0, "vms": []}', "version 0 and this Horda version 1: the Gateway needs an"),
        ("<b>Welcome</b>", "lets Horda in, but what answers there is no Gateway"),
        (
            '{"error": "CONFIG_ERROR", "message": "there is no setting <u>lgin</u>"}',
            "'s Gateway says: there is no setting <u>lgin</u>",
        ),
    ],
)
def test_a_gateway_that_horda_can_not_use(tower, open_window, desktop, state_path, line, problem):
    tower.says(line)
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    tower.set_up(public_key(dialog))
    say_same(dialog, desktop)
    wait_until(lambda: problem in said(dialog), 10)
    assert state.read(state_path).boxes == []


def test_a_box_that_does_not_answer(tower, open_window, desktop):
    tower.box.close()
    window = open_window()
    dialog = ask_for(window, desktop, tower.host)
    assert f"{tower.host} doesn't answer yet" in said(dialog)
    assert "Nothing answers ssh at 127.0.0.1" in said(dialog)
    assert button(dialog).text() == "Try again"


def test_says_why_a_box_can_not_be_asked(tower, open_window, desktop):
    window = open_window()
    dialog = ask_for(window, desktop, "tower.invalid")
    why = [line for line in labels_in(dialog) if line.startswith("Nothing answers ssh")]
    assert len(why) == 1
    # In the words of ssh-keyscan, once, though it asked for three kinds of key.
    assert why[0].startswith("Nothing answers ssh at tower.invalid, port 22: getaddrinfo tower")
    assert why[0].count("getaddrinfo") == 1


def test_a_name_that_ssh_keyscan_can_not_look_up(tower, boxes, open_window, desktop, state_path):
    """As in a Flatpak on Ubuntu, whose AppArmor keeps it from resolv.conf."""
    keyscan = boxes.bin / "ssh-keyscan"
    real = keyscan.resolve()
    keyscan.unlink()
    keyscan.write_text(
        "#!/bin/bash\n"
        f'[ "${{@: -1}}" != 127.0.0.1 ] || exec {real} "$@"\n'
        'echo "getaddrinfo ${@: -1}: Temporary failure in name resolution" >&2; exit 1\n'
    )
    keyscan.chmod(0o755)
    window = open_window()
    host = f"127.1:{tower.port}"  # which is looked up, and needs no DNS
    dialog = ask_for(window, desktop, host)
    assert tower.fingerprint.split()[1] in said(dialog)
    tower.set_up(public_key(dialog))
    say_same(dialog, desktop)
    wait_until(lambda: closed(window), 10)
    assert (state_path.parent / "known_boxes").read_text().split()[0] == host


def test_localhost_is_added_by_its_name(tower, open_window, desktop, state_path):
    window = open_window()
    host = f"localhost:{tower.port}"
    dialog = ask_for(window, desktop, host)
    tower.set_up(public_key(dialog))
    say_same(dialog, desktop)
    wait_until(lambda: closed(window), 10)
    assert state.read(state_path).boxes == [at(host)]
    assert (state_path.parent / "known_boxes").read_text().split()[0] == host


def test_says_why_horda_has_no_key_and_tries_again(tower, boxes, open_window, desktop, state_path):
    keygen = boxes.bin / "ssh-keygen"
    keygen.rename(boxes.bin / "away")
    window = open_window()
    new_box(window).setFocus()
    desktop.type(tower.host)
    desktop.press("Enter")
    wait_until(lambda: window.findChildren(AddBox))
    dialog = window.findChildren(AddBox)[0]
    wait_until(lambda: "Horda can't make its key: ssh-keygen didn't start" in said(dialog))
    desktop_waits(1)  # nor does the box's answer hide it
    assert "Horda can't make its key" in said(dialog)
    assert (command(dialog), button(dialog).text()) == ("", "Try again")
    (boxes.bin / "away").rename(keygen)
    button(dialog).click()
    wait_until(lambda: command(dialog) and tower.fingerprint.split()[1] in said(dialog))
    assert "Horda can't make its key" not in said(dialog)


def test_a_box_in_other_case_is_the_one_in_the_list(boxes, open_window, desktop):
    """Cancelled, the dialog would forget the key of the one that is there."""
    boxes.vm("tower", "web")
    window = open_window("tower")
    new_box(window).setFocus()
    desktop.type("Tower")
    desktop.press("Enter")
    wait_until(lambda: "tower is in the list already" in labels(window))
    assert closed(window)


def test_a_box_is_a_host_alone(boxes, open_window, desktop):
    window = open_window()
    new_box(window).setFocus()
    desktop.type("dev@tower")
    desktop.press("Enter")
    wait_until(lambda: "A box is a hostname alone: Horda always logs in as horda" in labels(window))
    assert closed(window)


def test_another_machine_at_the_boxs_address_is_refused(tower, tmp_path):
    """As the box that answers with another key than the one that the user accepted."""
    keys = Keys(tmp_path)
    keys.accept(at(tower.host), BoxKey("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIBhbiB6U"))
    asked = subprocess.run(keys.ask(at(tower.host), "report"), capture_output=True, text=True)
    assert asked.returncode == 255 and "Host key verification failed" in asked.stderr


def test_boxes_keys_are_kept_apart(tmp_path):
    keys = Keys(tmp_path / "a folder")
    one, two = BoxKey("ssh-ed25519", "AAAA"), BoxKey("ssh-rsa", "BBBB")
    keys.accept(at("Tower"), one)
    keys.accept(at("tower:8500"), one)
    keys.accept(at("Tower"), two)
    file = tmp_path / "a folder" / "known_boxes"
    assert file.read_text() == "tower:8500 ssh-ed25519 AAAA\ntower ssh-rsa BBBB\n"
    keys.forget(at("tower:8500"))
    assert file.read_text() == "tower ssh-rsa BBBB\n"


def test_what_a_gateway_says():
    assert parse('{"ok": true}') == {"ok": True}
    with pytest.raises(GatewayError) as refused:
        parse('{"error": "NO_SUCH_VM", "message": "this box has no VM x"}')
    assert (refused.value.code, refused.value.message) == ("NO_SUCH_VM", "this box has no VM x")
    for other in ("", "Welcome", "[]", "3"):
        with pytest.raises(ValueError, match="no Gateway"):
            parse(other)
