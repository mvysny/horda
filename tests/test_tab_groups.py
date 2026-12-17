"""The groups that the tabs come in, and their order."""

from horda.tab_groups import Group, arranged

WEB, PHONE = "1-web", "2-phone"


def test_a_folder_from_the_root_or_the_home_folder_goes_to_the_vms_own_group():
    assert Group.of(WEB, "work/shop") == Group(WEB, "work/shop")
    assert Group.of(WEB, "/etc") == Group.of(WEB, "") == Group(WEB)
    assert Group(WEB).own and not Group(WEB, "work/shop").own
    assert Group(WEB, "work/shop").name == "shop"


def test_the_vms_own_groups_first_then_by_digit_then_as_they_came():
    shop, api, notes, app = (Group(WEB, f"work/{name}") for name in ("shop", "api", "notes", "app"))
    given = {shop: 2, api: 1}
    groups = [notes, shop, Group(PHONE), app, api, Group(WEB)]
    assert arranged(groups, given.get, {}) == [Group(PHONE), Group(WEB), api, shop, notes, app]


def test_a_group_inside_a_project_comes_right_after_the_projects():
    shop, api = Group(WEB, "work/shop"), Group(WEB, "work/api")
    worktree = Group(WEB, "work/shop/.claude/worktrees/x")
    given = {shop: 2, api: 1}
    holders = {worktree: shop}
    assert arranged([worktree, shop, api], given.get, holders) == [api, shop, worktree]
    # Where the project would stand by its digit, also while it has no tabs.
    assert arranged([worktree, api], given.get, holders) == [api, worktree]
    # A project without a digit: right after it, or as it came if it has no tabs either.
    assert arranged([shop, api, worktree], {}.get, holders) == [shop, worktree, api]
    assert arranged([api, worktree], {}.get, holders) == [api, worktree]
