"""The groups that the tabs come in, their order, and the letters that stand for them."""

import pytest

from horda.tab_groups import Group, arranged, monogram

WEB, PHONE = "1-web", "2-phone"


def test_a_folder_from_the_root_or_the_home_folder_goes_to_the_vms_own_group():
    assert Group.of(WEB, "work/shop") == Group(WEB, "work/shop")
    assert Group.of(WEB, "/etc") == Group.of(WEB, "") == Group(WEB)
    assert Group(WEB).own and not Group(WEB, "work/shop").own
    assert Group(WEB, "work/shop").name == "shop"


def test_the_folders_groups_as_they_came_then_the_vms_own():
    shop, api, notes = (Group(WEB, f"work/{name}") for name in ("shop", "api", "notes"))
    groups = [notes, shop, Group(PHONE), api, Group(WEB)]
    assert arranged(groups, {}) == [notes, shop, api, Group(PHONE), Group(WEB)]


def test_a_group_inside_a_project_comes_right_after_the_projects():
    shop, api = Group(WEB, "work/shop"), Group(WEB, "work/api")
    worktree = Group(WEB, "work/shop/.claude/worktrees/x")
    holders = {worktree: shop}
    assert arranged([worktree, shop, api], holders) == [shop, worktree, api]
    assert arranged([shop, api, worktree], holders) == [shop, worktree, api]
    # As it came while the project has no tabs.
    assert arranged([api, worktree], holders) == [api, worktree]
    assert arranged([worktree, api], holders) == [worktree, api]


def test_the_worktrees_of_a_project_without_tabs_stay_together():
    shop, api = Group(WEB, "work/shop"), Group(WEB, "work/api")
    one, two = (Group(WEB, f"work/shop/.claude/worktrees/{name}") for name in ("one", "two"))
    holders = {one: shop, two: shop}
    assert arranged([one, api, two], holders) == [one, two, api]
    assert arranged([one, api, two, shop], holders) == [api, shop, one, two]


@pytest.mark.parametrize(
    ("name", "letters"),
    [
        ("thunderbird_desktop", "td"),
        ("horda-gateway", "hg"),
        ("shop", "sh"),
        ("Fix the cart", "ft"),
        ("Shop", "sh"),
        (".config", "co"),
        ("a", "a"),
        ("-", "-"),
        ("...", ".."),
        (" ", "?"),
        ("", "?"),
        # As a reader counts: a woman with a laptop, a flag, and an e with a mark of its own.
        ("\U0001f469\u200d\U0001f4bb-tools", "\U0001f469\u200d\U0001f4bbt"),
        ("\U0001f1eb\U0001f1eeshop", "\U0001f1eb\U0001f1ees"),
        ("e\u0301tude", "e\u0301t"),
        ("x" * 4000, "xx"),
        # A folder's name that is no UTF-8, as Python has it.
        ("\udcffshop", "\udcffs"),
    ],
)
def test_two_letters_stand_for_a_name(name, letters):
    assert monogram(name) == letters


def test_marks_piled_on_a_letter_are_cut():
    assert len(monogram("a" + "\u0301" * 4000)) <= 64
