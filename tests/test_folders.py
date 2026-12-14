import shutil
import subprocess
from pathlib import Path

import pytest

from horda.boxes import LOCAL, VM, State
from horda.folders import LIST_COMMAND, MOST_FOUND, Folder, Haystack
from tests.desktop import wait_until

WEB, PHONE = (VM(LOCAL, f"0-{name}", name, State.RUNNING) for name in ("web", "phone"))


def found(typed: str, listings: dict[VM, bytes]) -> list[Folder]:
    answers = []
    Haystack(listings).search(typed, lambda folders, error: answers.append((folders, error)))
    wait_until(lambda: answers)
    folders, error = answers[0]
    assert error is None
    return folders


@pytest.mark.parametrize("shell", ["bash", "fish"])
def test_lists_visible_folders_in_either_shell(tmp_path, shell):
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    home = tmp_path / "home"
    for folder in (
        "home/work/shop/.git/refs",
        "home/work/two\nlines",
        "home/.cache/x",
        "home/work/shop/node_modules/y",
        "data/api/v2",
    ):
        (tmp_path / folder).mkdir(parents=True)
    (home / "work" / "file").touch()
    # Through a link out of the home, but not into /proc or /sys, and a link to a file is no folder.
    for name, target in (
        ("api", tmp_path / "data" / "api"),
        ("proc", Path("/proc")),
        ("sys", Path("/sys")),
        ("file-link", home / "work" / "file"),
        ("nowhere", tmp_path / "nowhere"),
    ):
        (home / "work" / name).symlink_to(target)
    command = [shell, "-c", LIST_COMMAND]
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    output = subprocess.run(command, env=env, capture_output=True, check=True).stdout
    assert output.endswith(b"\0")
    assert set(output.split(b"\0")) == {
        b"work",
        b"work/shop",
        b"work/two\nlines",
        b"work/api",
        b"work/api/v2",
        b"",
    }


def test_finds_letters_in_order_in_every_vm():
    listings = {WEB: b"work\0work/shop-api\0", PHONE: b"work/shape\0music\0"}
    assert set(found("shap", listings)) == {
        Folder(WEB, "work/shop-api"),
        Folder(PHONE, "work/shape"),
    }
    assert found("w/shape", listings) == [Folder(PHONE, "work/shape")]
    assert found("nothing", listings) == []


def test_the_best_match_is_first():
    listings = {WEB: b"work/shop/api\0work/shop\0", PHONE: b""}
    assert [folder.path for folder in found("shop", listings)] == ["work/shop", "work/shop/api"]


def test_a_vm_can_not_pose_as_another():
    assert found("shop", {WEB: b"1\tshop\0", PHONE: b"x\0"}) == [Folder(WEB, "1\tshop")]
    assert found("1", {WEB: b"x\0", PHONE: b"y\0"}) == []


def test_survives_any_folder_name():
    assert found("two", {WEB: b"two\nlines\0"}) == [Folder(WEB, "two\nlines")]
    assert found("utf", {WEB: b"not-utf8-\xff\0"}) == [
        Folder(WEB, "not-utf8-\N{REPLACEMENT CHARACTER}")
    ]


def test_ignores_the_users_own_fzf_options(monkeypatch):
    monkeypatch.setenv("FZF_DEFAULT_OPTS", "--print-query --exact")
    assert found("shp", {WEB: b"shop\0"}) == [Folder(WEB, "shop")]


def test_stops_at_more_than_anybody_reads():
    assert len(found("shop", {WEB: b"shop\0" * (MOST_FOUND + 1)})) == MOST_FOUND


def test_says_when_fzf_is_missing(monkeypatch, tmp_path):
    (tmp_path / "env").symlink_to(shutil.which("env"))
    monkeypatch.setenv("PATH", str(tmp_path))
    answers = []
    Haystack({WEB: b"shop\0"}).search("shop", lambda *answer: answers.append(answer))
    wait_until(lambda: answers)
    assert answers[0][0] == [] and "fzf" in answers[0][1]
