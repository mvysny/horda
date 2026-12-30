import shutil
import subprocess
from pathlib import Path

import pytest

from horda.folders import (
    LIST_COMMAND,
    MOST_FOUND,
    PROJECT_MARKS,
    Folder,
    Haystack,
    Listing,
    parse_listing,
    search,
)
from horda.hosts import VM, State, at
from tests.support.desktop import wait_until

WEB, PHONE = (VM(at("tower"), f"0-{name}", name, State.RUNNING) for name in ("web", "phone"))


def found(typed: str, listings: dict[VM, Listing]) -> list[Folder]:
    answers = []
    Haystack(listings).search(typed, lambda folders, error: answers.append((folders, error)))
    wait_until(lambda: answers)
    folders, error = answers[0]
    assert error is None
    return folders


@pytest.mark.parametrize("shell", ["bash", "fish"])
def test_lists_visible_folders_and_projects_in_either_shell(tmp_path, shell):
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    home = tmp_path / "home"
    for folder in (
        "home/work/shop/.git/refs",
        "home/work/shop/src/main",
        "home/work/tools/src",
        "home/work/two\nlines",
        "home/.cache/x",
        "home/work/notes/node_modules/y",
        "home/snap/firefox/common",
        "home/work/snap",
        "data/api/v2",
    ):
        (tmp_path / folder).mkdir(parents=True)
    (home / "work" / "file").touch()
    (home / "snap" / "firefox" / "package.json").touch()
    (home / "work" / "tools" / "Cargo.toml").touch()
    # A worktree, where .git is a file.
    (home / "work" / "shop-fix").mkdir()
    (home / "work" / "shop-fix" / ".git").write_text("gitdir: ../shop/.git/worktrees/fix\n")
    # The home itself is never a project.
    (home / "package.json").touch()
    for i, mark in enumerate(PROJECT_MARKS):
        (home / "kinds" / str(i)).mkdir(parents=True)
        (home / "kinds" / str(i) / mark).touch()
    # Through a link out of the home, but not into /proc, /sys or the whole system, and a link to a
    # file is no folder.
    for name, target in (
        ("api", tmp_path / "data" / "api"),
        ("proc", Path("/proc")),
        ("sys", Path("/sys/devices")),  # in a Flatpak, /sys itself is an ordinary folder
        ("root", Path("/")),
        ("file-link", home / "work" / "file"),
        ("nowhere", tmp_path / "nowhere"),
    ):
        (home / "work" / name).symlink_to(target)
    command = [shell, "-c", LIST_COMMAND]
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    output = subprocess.run(command, env=env, capture_output=True, check=True).stdout
    assert output.endswith(b"\0")
    # Not only left out: whatever is in a repository can't flood the list.
    assert b"work/shop/src" not in output
    listing = parse_listing(output)
    kinds = {b"kinds/%d" % i for i in range(len(PROJECT_MARKS))}
    assert set(listing.projects.split(b"\0")) == {
        b"work/shop",
        b"work/shop-fix",
        b"work/tools",
        *kinds,
        b"",
    }
    assert set(listing.others.split(b"\0")) == {
        b"kinds",
        b"work",
        b"work/notes",
        b"work/snap",
        b"work/two\nlines",
        b"work/api",
        b"work/api/v2",
        b"",
    }


def test_a_project_hides_the_folders_inside_it_in_whatever_order_they_come():
    output = (
        b"dwork\0dwork/shop/api\0pwork/shop/api/pom.xml\0dwork/shop\0pwork/shop/.git\0"
        b"dwork/shopping\0dwork/shop/api/src\0"
    )
    assert parse_listing(output) == Listing(
        projects=b"work/shop\0", others=b"work\0work/shopping\0"
    )


def test_the_home_is_never_a_project():
    assert parse_listing(b"ppackage.json\0p.git\0dwork\0") == Listing(others=b"work\0")


def test_a_listing_has_its_folders_and_those_inside_its_projects():
    listing = Listing(projects=b"work/shop\0", others=b"work\0")
    assert listing.count == 2
    assert all(map(listing.has, ["work", "work/shop", "work/shop/api", "work/shop/api/src"]))
    assert not any(map(listing.has, ["wor", "work/shopping", "work/shopping/x", "music"]))


def test_a_listing_knows_the_project_that_holds_a_folder():
    listing = Listing(projects=b"work/shop\0work/api\0", others=b"work\0")
    assert listing.holder("work/shop/.claude/worktrees/x") == "work/shop"
    assert listing.holder("work/api/src") == "work/api"
    # Never the folder itself, nor one that only starts as a project does.
    assert [listing.holder(path) for path in ["work/shop", "work", "work/shopping/x"]] == [None] * 3


def test_finds_letters_in_order_in_every_vm():
    listings = {
        WEB: Listing(projects=b"work/shop-api\0", others=b"work\0"),
        PHONE: Listing(others=b"work/shape\0music\0"),
    }
    assert set(found("shap", listings)) == {
        Folder(WEB, "work/shop-api"),
        Folder(PHONE, "work/shape"),
    }
    assert found("w/shape", listings) == [Folder(PHONE, "work/shape")]
    assert found("nothing", listings) == []


def test_the_best_match_is_first():
    listings = {WEB: Listing(others=b"work/shop/api\0work/shop\0"), PHONE: Listing()}
    assert [folder.path for folder in found("shop", listings)] == ["work/shop", "work/shop/api"]


def test_projects_come_first_in_every_vm_then_the_best_match():
    listings = {
        WEB: Listing(projects=b"work/acme/billing\0", others=b"work\0work/acme\0"),
        PHONE: Listing(projects=b"acme-docs\0"),
    }
    assert found("acme", listings) == [
        Folder(PHONE, "acme-docs"),
        Folder(WEB, "work/acme/billing"),
        Folder(WEB, "work/acme"),
    ]


def test_a_vm_can_not_pose_as_another():
    listings = {WEB: Listing(projects=b"1\tapi\0", others=b"1\tshop\0"), PHONE: Listing(b"x\0")}
    assert found("shop", listings) == [Folder(WEB, "1\tshop")]
    assert found("api", listings) == [Folder(WEB, "1\tapi")]
    assert found("1", {WEB: Listing(b"x\0", b"y\0"), PHONE: Listing(b"z\0", b"w\0")}) == []


def test_survives_any_folder_name():
    assert found("two", {WEB: Listing(others=b"two\nlines\0")}) == [Folder(WEB, "two\nlines")]
    assert found("utf", {WEB: Listing(others=b"not-utf8-\xff\0")}) == [
        Folder(WEB, "not-utf8-\N{REPLACEMENT CHARACTER}")
    ]


def test_ignores_the_users_own_fzf_options(monkeypatch):
    monkeypatch.setenv("FZF_DEFAULT_OPTS", "--print-query --exact")
    assert found("shp", {WEB: Listing(others=b"shop\0")}) == [Folder(WEB, "shop")]


def test_stops_at_more_than_anybody_reads():
    many = Listing(projects=b"shop\0" * (MOST_FOUND + 1), others=b"shopping\0")
    assert found("shop", {WEB: many}) == [Folder(WEB, "shop")] * MOST_FOUND
    few = MOST_FOUND - 10
    some = Listing(projects=b"shop\0" * few, others=b"shopping\0" * few)
    names = [folder.name for folder in found("shop", {WEB: some})]
    assert names == ["shop"] * few + ["shopping"] * 10


def found_among(typed: str, folders: list[Folder]) -> list[Folder]:
    answers = []
    search(folders, typed, lambda found, error: answers.append((found, error)))
    wait_until(lambda: answers)
    found, error = answers[0]
    assert error is None
    return found


def test_finds_among_a_few_folders_the_best_first_and_of_two_as_good_the_one_given_first():
    shelf, shell = Folder(WEB, "work/shelf"), Folder(PHONE, "work/shell")
    shop = Folder(PHONE, "work/shop")
    assert found_among("sh", [shelf, shell, shop]) == [shop, shelf, shell]
    assert found_among("sh", [shell, shelf]) == [shell, shelf]
    assert found_among("shel", [shop, shell]) == [shell]
    assert found_among("web", [shelf]) == []  # the VM's name is no part of the folder's


def test_finds_among_a_few_folders_those_in_a_running_vm_first():
    off = VM(at("tower"), "0-attic", "attic", State.OFF)
    paused = VM(at("tower"), "0-cellar", "cellar", State.OTHER)
    shop, shed = Folder(off, "work/shop"), Folder(paused, "work/shed")
    shelf, shopping = Folder(WEB, "work/shelf"), Folder(PHONE, "work/acme/shopping")
    # Also before a better match, and each part in fzf's order.
    assert found_among("shop", [shop, shopping]) == [shopping, shop]
    assert found_among("sh", [shop, shed, shopping, shelf]) == [shelf, shopping, shop, shed]
    assert found_among("shop", [shop, shelf]) == [shop]


def test_a_folder_among_a_few_may_be_called_anything():
    folders = [Folder(WEB, "0\tapi"), Folder(WEB, "nul\0x"), Folder(WEB, "two\nlines")]
    assert found_among("0", folders) == [Folder(WEB, "0\tapi")]
    assert found_among("nul", folders) == []
    assert found_among("two", folders) == [Folder(WEB, "two\nlines")]


def test_says_when_fzf_is_missing(monkeypatch, tmp_path):
    (tmp_path / "env").symlink_to(shutil.which("env"))
    monkeypatch.setenv("PATH", str(tmp_path))
    answers = []
    Haystack({WEB: Listing(b"api\0", b"shop\0")}).search("shop", lambda *a: answers.append(a))
    wait_until(lambda: answers)
    assert answers[0][0] == [] and "fzf" in answers[0][1]
