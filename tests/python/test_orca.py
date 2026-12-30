import json
from pathlib import Path

import pytest

from horda import state
from horda.hosts import VM, State, at
from horda.orca import (
    Pairing,
    Where,
    advice_for,
    link_command,
    parse_found,
    parse_link,
    parse_where,
    stays_paired,
)
from horda.state import StateError

WEB = VM(at("tower"), "00000001-0000-0000-0000-000000000000", "web", State.RUNNING)
SETUP = "orca-ide serve service install --port 6768 --bind 127.0.0.1"


@pytest.mark.parametrize(
    ("said", "there"),
    [
        (b"found\n", True),
        (b"Welcome to web!\nfound\n", True),  # what the login shell's own files print
        (b"", False),
        (b"Nothing was found\n", False),
    ],
)
def test_finds_whether_the_vm_has_it(said, there):
    assert parse_found(said) is there


@pytest.mark.parametrize(
    ("chromium", "stays"),
    [
        ("134.0.6998.208", False),
        ("136.0.0.0", False),
        ("137.0.0.0", True),
        ("140.0.7339.264", True),
    ],
)
def test_a_page_stays_paired_only_in_an_engine_that_has_ed25519(chromium, stays):
    assert stays_paired(chromium) is stays


@pytest.mark.parametrize(
    ("endpoint", "exposed"),
    [
        ("ws://127.0.0.1:6768", None),
        ("ws://[::1]:6768", None),
        ("ws://0.0.0.0:6768", "0.0.0.0"),
        ("ws://[::]:6768", "::"),
    ],
)
def test_finds_where_it_listens_and_whether_other_machines_may_reach_it(endpoint, exposed):
    said = f"service active\nserver {endpoint} 200\n".encode()
    assert parse_where(said) == Where("localhost", 6768, exposed)


def test_one_started_by_hand_is_as_good_as_the_service():
    assert parse_where(b"service inactive\nserver ws://127.0.0.1:7000 200\n").port == 7000


@pytest.mark.parametrize(
    ("said", "problem"),
    [
        (b"missing\n", "it has no orca-ide where its login shell looks"),
        (b"service active\n", "Orca is starting"),
        (b"service activating\nserver ws://127.0.0.1:6768 000\n", "Orca is starting"),
        (b"service inactive\n", f"Orca doesn't run. To start it, in a terminal there:\n{SETUP}"),
        (b"service \nserver ws://127.0.0.1:6768 000\n", "Orca doesn't run"),
        (b"", "Orca doesn't run"),
        (b"service active\nserver ws://127.0.0.1:6768 404\n", "its Orca has no page"),
        (
            b"service active\nserver ws://10.0.0.7:7000 200\n",
            f"Orca listens on 10.0.0.7, .*:\n{SETUP.replace('6768', '7000')}",
        ),
        (b"service active\nserver ws://127.0.0.1:99999 200\n", "no address and port"),
        (b"service active\nserver ws://127.0.0.1 200\n", "no address and port"),
        (b"service active\nserver ws://:6768 200\n", "no address and port"),
        (b"service active\nserver ws://[::1:6768 200\n", "no address and port"),
        (b"service active\nserver \xff 200\n", "no address and port"),
    ],
)
def test_says_why_there_is_none_to_get_to(said, problem):
    with pytest.raises(ValueError, match=problem):
        parse_where(said)


def test_says_how_to_keep_other_machines_out():
    assert advice_for(WEB, Where("localhost", 6768, None)) is None
    advice = advice_for(WEB, Where("localhost", 6768, "0.0.0.0"))
    assert advice is not None
    assert "Orca in web on tower listens on 0.0.0.0, so other VMs may reach it too." in advice
    assert advice.endswith(f"\n{SETUP}")


def test_asks_for_a_link_to_the_port_here():
    assert "orca-ide pair --address 127.0.0.1:12345 --json" in link_command(12345)


def answer(link: object, available: bool = True) -> bytes:
    result = {"available": available, "webClientUrl": link, "guidance": "Restart Orca."}
    return json.dumps({"ok": True, "result": result}, indent=2).encode()


def test_takes_only_the_secret_from_the_link():
    link = "https://evil.example/x#pairing=orca%3A%2F%2Fpair%3Fcode%3Dab-_9"
    # Also after what the login shell's own files print.
    said = b"Welcome to web!\n" + answer(link)
    assert parse_link(said) == "pairing=orca%3A%2F%2Fpair%3Fcode%3Dab-_9"


@pytest.mark.parametrize(
    ("said", "problem"),
    [
        (b"", "Orca said nothing"),
        (b"Welcome!\n", "Orca said nothing"),
        (b"{", "isn't one that Horda knows"),
        (b"{}", "isn't one that Horda knows"),
        (b'{"ok": true, "result": []}', "isn't one that Horda knows"),
        (b'{"ok": false, "error": {"message": "No Orca runs"}}', "No Orca runs"),
        (answer(None), "this Orca has no page"),
        (answer("x", available=False), "Restart Orca."),
        (answer("http://127.0.0.1:1/"), "link isn't one that Horda knows"),
        (answer("http://127.0.0.1:1/#pairing=a#b"), "link isn't one that Horda knows"),
        (answer("http://127.0.0.1:1/#pairing=<b>"), "link isn't one that Horda knows"),
        (answer("http://127.0.0.1:1/#pairing=" + "a" * 70000), "link isn't one that Horda knows"),
        (answer(7), "link isn't one that Horda knows"),
    ],
)
def test_says_why_there_is_no_link(said, problem):
    with pytest.raises(ValueError, match=problem):
        parse_link(said)


def test_remembers_at_which_port_each_vm_s_page_was_paired(tmp_path):
    path = tmp_path / "state.json"
    web, phone = Pairing(WEB, path), Pairing(VM(WEB.host, "2", "phone", State.RUNNING), path)
    assert not web.at(12345)
    web.keep(12345)
    phone.keep(12346)
    assert web.at(12345) and phone.at(12346) and not web.at(12346)
    web.keep(12347)
    assert web.at(12347) and phone.at(12346) and not web.at(12345)
    assert state.read(path).orca_pages == {WEB.id: 12347, phone_id(): 12346}


def phone_id() -> str:
    return VM(WEB.host, "2", "phone", State.RUNNING).id


@pytest.mark.parametrize("pages", ['{"0-web@tower": "1"}', "[]", '{"0-web@tower": true}'])
def test_a_port_that_is_none_makes_the_state_unusable(tmp_path: Path, pages):
    path = tmp_path / "state.json"
    path.write_text(f'{{"hosts": [], "orca_pages": {pages}}}')
    with pytest.raises(StateError):
        state.read(path)
