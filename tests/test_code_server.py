import os
import time
from pathlib import Path

import pytest

from horda.code_server import (
    APP_PORTS,
    FIRST_APP_PORT,
    FIRST_PORT,
    PORTS,
    CodeServer,
    Settings,
    advice_for,
    app_port,
    local_port,
    parse_settings,
)
from horda.folders import Folder
from horda.gateway import Keys
from horda.hosts import VM, State, at
from horda.way import Way

WEB = VM(at("tower"), "00000001-0000-0000-0000-000000000000", "web", State.RUNNING)
KEYS = Keys(Path("/nonexistent"))


def settings(*lines: str) -> Settings:
    return parse_settings("\n".join(["/home/dev", *lines]).encode())


@pytest.mark.parametrize(
    ("bind", "host", "port"),
    [
        ("bind-addr: 127.0.0.1:8080", "127.0.0.1", 8080),
        ("bind-addr: 0.0.0.0:5000", "127.0.0.1", 5000),
        ("bind-addr: '[::]:5000'", "[::1]", 5000),
        ("bind-addr: localhost:5000", "localhost", 5000),
        ("bind-addr: 10.0.0.7", "10.0.0.7", 80),
        ("bind-addr: 127.0.0.1:8080\nport: 5000", "127.0.0.1", 5000),
        ("auth: password", "localhost", 8080),
    ],
)
def test_finds_where_it_listens(bind, host, port):
    found = settings(bind)
    assert (found.host, found.port) == (host, port)


@pytest.mark.parametrize(
    ("lines", "exposed"),
    [
        ("bind-addr: 0.0.0.0:5000", "0.0.0.0"),
        ("bind-addr: '[::]:5000'", "::"),
        ("bind-addr: 10.0.0.7:5000", "10.0.0.7"),
        ("bind-addr: 127.0.0.1:5000\nhost: 0.0.0.0", "0.0.0.0"),
        ("bind-addr: 127.0.0.1:5000", None),
        ("bind-addr: '[::1]:5000'", None),
        ("bind-addr: localhost:5000", None),
        ("auth: password", None),
    ],
)
def test_finds_whether_other_machines_may_reach_it(lines, exposed):
    assert settings(lines).exposed == exposed


@pytest.mark.parametrize(
    ("lines", "listens", "change"),
    [
        (
            "bind-addr: 127.0.0.1:8080",
            "on port 8080, which many web apps want too",
            "its port to another, such as 5000",
        ),
        (
            "bind-addr: 10.0.0.7:5000",
            "on 10.0.0.7, so other VMs may reach it too",
            "its address to 127.0.0.1",
        ),
        (
            "bind-addr: 0.0.0.0:8080",
            "on 0.0.0.0, so other VMs may reach it too, and on port 8080, which many web apps want"
            " too",
            "its address to 127.0.0.1 and its port to another, such as 5000",
        ),
    ],
)
def test_says_what_to_change_and_the_command_that_restarts_it(lines, listens, change):
    assert advice_for(WEB, settings(lines)) == (
        f"code-server in web on tower listens {listens}. Set {change} in"
        " ~/.config/code-server/config.yaml there: Horda reaches it all the same."
        " Then restart it in a terminal there, which ends what runs in code-server's own"
        " terminals:\n"
        "sudo systemctl restart code-server@$USER"
    )


def test_has_no_advice_for_the_settings_that_the_readme_recommends():
    assert advice_for(WEB, settings("bind-addr: 127.0.0.1:5000")) is None


@pytest.mark.parametrize(
    ("lines", "password"),
    [
        ("auth: password\npassword: 0123", "0123"),
        ("password: 'it''s # this'", "it's # this"),
        ("auth: none\npassword: x", None),
        ("password: x\nhashed-password: $argon2i$x", None),
        ("auth: password", None),
    ],
)
def test_finds_the_password(lines, password):
    assert settings(lines).password == password


@pytest.mark.parametrize(
    ("lines", "complaint"),
    [
        ("", "not a list of settings"),
        ("password: 'secret", "not a list of settings"),
        ("[" * 5000, "not a list of settings"),
        ("socket: /run/x", "needs a bind-addr"),
        ("cert: true", "set it to false"),
        ("bind-addr: 127.0.0.1:99999", "no address and port"),
        ("bind-addr: 127.0.0.1:22:127.0.0.1", "no address and port"),
        ("bind-addr: evil.example:80", "no address and port"),
        ("port: 0", "no address and port"),
        ("port: [1]", "no address and port"),
    ],
)
def test_explains_settings_it_can_not_use(lines, complaint):
    with pytest.raises(ValueError, match=complaint) as error:
        settings(lines)
    assert "secret" not in str(error.value)


def test_never_shows_the_password_by_accident():
    assert "secret" not in repr(settings("password: secret"))


def test_a_small_file_can_not_keep_it_busy():
    # Each list refers to the one before seven times: as a text, the last would be 7**9 x-es.
    lists = [f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 7)}]" for i in range(1, 10)]
    started = time.monotonic()
    for name in ("bind-addr", "host", "port"):
        with pytest.raises(ValueError, match="no address and port"):
            settings("a0: &a0 x", *lists, f"{name}: *a9")
    assert time.monotonic() - started < 0.5


def test_a_vm_keeps_its_port():
    vms = [
        VM(at("tower"), f"{i:08}-0000-0000-0000-000000000000", "web", State.RUNNING) for i in (1, 2)
    ]
    ports = [local_port(vm) for vm in vms]
    assert ports == [local_port(vm) for vm in vms]
    assert all(20000 <= port < 32000 for port in ports)


def test_a_vm_whose_port_another_has_gets_the_next_free_one():
    vms = (
        VM(at("tower"), f"{i:08}-0000-0000-0000-000000000000", "web", State.OFF)
        for i in range(10**6)
    )
    vm = next(vms)
    port = local_port(vm)
    assert local_port(vm, {port, port + 1}) == port + 2
    # After the last one comes the first one.
    last = next(vm for vm in vms if local_port(vm) == FIRST_PORT + PORTS - 1)
    assert local_port(last, {FIRST_PORT + PORTS - 1}) == FIRST_PORT


def test_a_copy_of_a_vm_on_another_host_has_another_port():
    uuid = "00000001-0000-0000-0000-000000000000"
    copies = [
        VM(host, uuid, "web", State.RUNNING) for host in (at("localhost"), at("tower"), at("attic"))
    ]
    assert len({local_port(vm) for vm in copies}) == 3


@pytest.mark.parametrize(
    ("address", "folder"),
    [
        ("http://127.0.0.1:20001/?folder=/home/dev/work/shop", "work/shop"),
        ("http://127.0.0.1:20001/?folder=%2Fhome%2Fdev%2Fwork%2Fshop-wt&payload=x", "work/shop-wt"),
        ("http://127.0.0.1:20001/?folder=/home/dev//work/shop/", "work/shop"),
        ("http://127.0.0.1:20001/?folder=/home/dev", ""),
        ("http://127.0.0.1:20001/?folder=/srv/shop", "/srv/shop"),
        ("http://127.0.0.1:20001/?folder=/home/dev/../../etc", "/etc"),
        ("http://127.0.0.1:20001/?workspace=/home/dev/shop.code-workspace", None),
        ("http://127.0.0.1:20001/?ew=true", None),
        ("http://127.0.0.1:20001/proxy/3000/?folder=/home/dev/work/shop", None),
        ("http://127.0.0.1:20002/?folder=/home/dev/work/shop", None),
        ("http://127.0.0.1:200011/?folder=/home/dev/work/shop", None),
        ("http://127.0.0.1:20001@example.com/?folder=/home/dev/work/shop", None),
        ("https://127.0.0.1:20001/?folder=/home/dev/work/shop", None),
        ("https://example.com/?folder=/home/dev/work/shop", None),
    ],
)
def test_finds_the_folder_of_its_own_page_only(address, folder):
    server = CodeServer(Way(WEB, KEYS), 20001)
    server.server.settings = settings("bind-addr: 127.0.0.1:8080")
    assert server.folder_at(address) == folder


def test_opens_a_folder_whose_name_is_not_utf_8():
    server = CodeServer(Way(WEB, KEYS), 20001)
    server.server.settings = settings("bind-addr: 127.0.0.1:8080")
    query = server.query(Folder(WEB, os.fsdecode(b"\xff shop")))
    assert query == f"?folder={server.settings.home}/%FF%20shop"


def test_finds_no_folder_before_it_connected():
    server = CodeServer(Way(WEB, KEYS), 20001)
    assert server.folder_at("http://127.0.0.1:20001/?folder=/home/dev/work/shop") is None


@pytest.mark.parametrize(
    ("address", "app"),
    [
        ("http://127.0.0.1:20001/proxy/8080/", (8080, "/")),
        ("http://127.0.0.1:20001/proxy/8080", (8080, "/")),
        ("http://127.0.0.1:20001/proxy/5173/shop/cart?id=7&x#top", (5173, "/shop/cart?id=7&x#top")),
        ("http://127.0.0.1:20001/absproxy/3000/app/?x=1", (3000, "/absproxy/3000/app/?x=1")),
        ("http://127.0.0.1:20001/proxy/65535/", (65535, "/")),
        ("http://127.0.0.1:20001/proxy/0/", None),
        ("http://127.0.0.1:20001/proxy/65536/", None),
        ("http://127.0.0.1:20001/proxy/80x/", None),
        ("http://127.0.0.1:20001/proxy/-1/", None),
        ("http://127.0.0.1:20001/proxy/", None),
        ("http://127.0.0.1:20001/other/proxy/8080/", None),
        ("http://127.0.0.1:20001/?folder=/home/dev/work/shop", None),
        ("http://127.0.0.1:20002/proxy/8080/", None),
        ("http://127.0.0.1:20001@example.com/proxy/8080/", None),
        ("https://127.0.0.1:20001/proxy/8080/", None),
        ("http://localhost:8080/", None),
    ],
)
def test_finds_the_app_of_its_own_page_only(address, app):
    assert CodeServer(Way(WEB, KEYS), 20001).app_at(address) == app


def test_an_app_keeps_its_port_of_horda_s_own():
    ports = [app_port(WEB, port, lambda _: True) for port in (8080, 8081, 8080)]
    assert ports[0] == ports[2] != ports[1]
    assert all(FIRST_APP_PORT <= port < FIRST_APP_PORT + APP_PORTS for port in ports)
    assert FIRST_APP_PORT + APP_PORTS <= FIRST_PORT


def test_an_app_whose_port_is_taken_gets_the_next_free_one():
    port = app_port(WEB, 8080, lambda _: True)
    taken = {port, port + 1}
    assert app_port(WEB, 8080, lambda here: here not in taken) == port + 2
    with pytest.raises(ValueError, match="ports for apps are taken"):
        app_port(WEB, 8080, lambda _: False)
