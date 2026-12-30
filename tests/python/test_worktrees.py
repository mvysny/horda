"""What git says of a project's worktrees, and what Horda makes of it: the commands run by real
shells, in a home folder of the test's own."""

import shutil
import subprocess
from pathlib import Path

import pytest

from horda import worktrees
from horda.ssh import in_sh
from horda.worktrees import GONE, NO_GIT, NO_WORKTREE, Losses, Project, Worktree, at
from tests.support.hosts import Hosts, commit, git

FIX = Worktree("work/shop", "fix")


@pytest.fixture
def vm(tmp_path: Path) -> Path:
    """Only its home folder counts: nothing here asks tmux."""
    (tmp_path / "home").mkdir()
    return tmp_path


@pytest.fixture
def shop(vm: Path) -> Path:
    """The repository `work/shop` in the home folder."""
    return Hosts(vm, vm, vm).repository(vm, "work/shop")


def run(vm: Path, command: str, shell: str = "bash", path: str = "/usr/bin:/bin"):
    """Runs it as ssh does, by the VM's login shell, in the home folder."""
    program = shutil.which(shell)
    if program is None:
        pytest.skip(f"no {shell} here")
    environment = {"HOME": str(vm / "home"), "PATH": path, "GIT_CONFIG_NOSYSTEM": "1"}
    argv = [program, "-c", in_sh(command)]
    return subprocess.run(argv, env=environment, cwd=vm / "home", capture_output=True)


def listed(vm: Path, folder: str) -> Project:
    answer = run(vm, worktrees.list_command(folder))
    assert answer.returncode == 0, answer.stderr
    return worktrees.parse_project(folder, answer.stdout)


def add(vm: Path, worktree: Worktree, folder: str = "", shell: str = "bash") -> None:
    answer = run(vm, worktrees.add_command(folder or worktree.project, worktree), shell)
    assert answer.returncode == 0, answer.stderr


def losses(vm: Path, worktree: Worktree) -> Losses:
    answer = run(vm, worktrees.losses_command(worktree, []))
    assert answer.returncode == 0, answer.stderr
    return worktrees.parse_losses(answer.stdout)


def branches(shop: Path) -> list[str]:
    return git(shop, "branch", "--format=%(refname:short)").split()


def test_a_folder_is_a_worktree_by_its_path():
    assert at("work/shop/.claude/worktrees/fix") == FIX
    assert FIX.folder == "work/shop/.claude/worktrees/fix"
    assert FIX.project_name == "shop" and FIX.branch == "worktree-fix"
    others = ["", "work/shop", "work/shop/.claude/worktrees", "work/shop/.claude/worktrees/fix/src"]
    assert [at(folder) for folder in [*others, ".claude/worktrees/fix"]] == [None] * 5


@pytest.mark.parametrize("shell", ["bash", "fish"])
def test_makes_one_on_a_branch_of_its_own_and_lists_it(vm, shop, shell):
    add(vm, FIX, shell=shell)
    there = shop / ".claude/worktrees/fix"
    assert (there / "shop.py").exists()
    assert git(there, "branch", "--show-current").strip() == "worktree-fix"
    # Whoever made it, and on whatever branch; but not one elsewhere.
    git(shop, "worktree", "add", "-q", "-b", "other", ".claude/worktrees/api")
    git(shop, "worktree", "add", "-q", "--detach", ".claude/worktrees/loose")
    git(shop, "worktree", "add", "-q", "-b", "beside", "../shop.worktrees/beside")
    api, loose = Worktree("work/shop", "api"), Worktree("work/shop", "loose")
    project = Project("work/shop", {api: "other", FIX: "worktree-fix", loose: ""})
    assert listed(vm, "work/shop") == project
    # Nor is one listed whose folder was deleted by hand.
    shutil.rmtree(shop / ".claude/worktrees/api")
    assert list(listed(vm, "work/shop").worktrees) == [FIX, loose]


def test_the_project_is_found_from_anywhere_in_it(vm, shop):
    add(vm, FIX)
    (shop / "src/main").mkdir(parents=True)
    (shop / ".claude/worktrees/fix/src").mkdir()
    git(shop, "worktree", "add", "-q", "-b", "beside", "../shop.worktrees/beside")
    for folder in ("src/main", ".claude/worktrees/fix", ".claude/worktrees/fix/src"):
        assert listed(vm, f"work/shop/{folder}") == Project("work/shop", {FIX: "worktree-fix"})
    assert listed(vm, "work/shop.worktrees/beside").folder == "work/shop"


def test_a_project_behind_a_link_goes_by_the_name_that_the_user_opened(vm, shop):
    (vm / "home/shop").symlink_to(shop)
    worktree = Worktree("shop", "fix")
    add(vm, worktree)
    assert listed(vm, "shop") == Project("shop", {worktree: "worktree-fix"})


def test_a_link_into_a_project_finds_the_project_and_not_the_folder_of_the_link(vm, shop):
    (shop / "src").mkdir()
    (vm / "home/links").mkdir()
    (vm / "home/links/src").symlink_to(shop / "src")
    assert listed(vm, "links/src").folder == "work/shop"
    # A project outside the home, through a link to it.
    elsewhere = vm / "elsewhere"
    shutil.move(shop, elsewhere)
    (vm / "home/links/shop").symlink_to(elsewhere)
    assert listed(vm, "links/shop/src").folder == "links/shop"


def test_a_repository_above_the_home_folder_is_none_of_hordas(vm):
    (vm / "home/work/notes").mkdir(parents=True)
    git(vm, "init", "-q")
    with pytest.raises(ValueError, match="in the home folder only"):
        listed(vm, "work/notes")


def test_says_why_a_folder_has_no_worktrees(vm, shop, tmp_path):
    (vm / "home/notes").mkdir()
    answer = run(vm, worktrees.list_command("notes"))
    assert answer.returncode == 1 and b"not a git repository" in answer.stderr
    # Horda opens no folder outside the home, and the home itself is no project.
    elsewhere = tmp_path / "elsewhere"
    shutil.move(shop, elsewhere)
    git(elsewhere, "worktree", "add", "-q", "-b", "far", str(shop))
    with pytest.raises(ValueError, match="in the home folder only"):
        listed(vm, "work/shop")
    git(vm / "home", "init", "-q")
    with pytest.raises(ValueError, match="in the home folder only"):
        listed(vm, "notes")


def test_every_command_says_when_the_vm_has_no_git(vm, shop, tmp_path):
    add(vm, FIX)
    tools = tmp_path / "tools"
    tools.mkdir()
    for tool in ("sh", "base64", "sed"):
        (tools / tool).symlink_to(shutil.which(tool))
    for command in (
        worktrees.list_command("work/shop"),
        worktrees.add_command("work/shop", FIX),
        worktrees.losses_command(FIX, []),
        worktrees.remove_command(FIX, [], False),
    ):
        assert run(vm, command, path=str(tools)).returncode == NO_GIT


def test_starts_from_the_commit_that_the_folder_has(vm, shop):
    add(vm, FIX)
    there = shop / ".claude/worktrees/fix"
    (there / "basket.py").write_text("")
    commit(there, "two")
    add(vm, Worktree("work/shop", "next"), folder=FIX.folder)
    assert (shop / ".claude/worktrees/next/basket.py").exists()


@pytest.mark.parametrize("name", ["fix; touch oops", "a b", "..", "-x..y", "$(touch oops)"])
def test_a_name_is_never_part_of_a_command_and_git_refuses_what_is_no_branch(vm, shop, name):
    answer = run(vm, worktrees.add_command("work/shop", Worktree("work/shop", name)))
    assert answer.returncode != 0 and b"not a valid branch name" in answer.stderr
    assert not list(vm.rglob("oops"))
    assert branches(shop) == ["master"]


def test_says_what_would_be_lost_and_what_stays(vm, shop):
    add(vm, FIX)
    assert losses(vm, FIX) == Losses(into="master") and losses(vm, FIX).merged
    there = shop / ".claude/worktrees/fix"
    (there / ".env").write_text("SECRET=1")  # ignored: git says nothing of it
    (there / "two.py").write_text("")
    commit(there, "two")
    (there / "shop.py").write_text("changed\n")
    for name in ("12", "a b.txt", "čaj.txt", "d", "e"):
        (there / name).write_text("")
    found = losses(vm, FIX)
    assert (found.changed, found.kept, found.commits) == (6, 1, 0)
    # `12` is a file, not how many there are; git quotes a name with a space.
    assert found.files == ["shop.py", "12", '"a b.txt"', "d", "e"]
    assert found.forced and found.locked is None and not found.submodules
    assert (found.unmerged, found.into, found.merged) == (1, "master", False)
    # Merged, its commit is no more its branch's alone.
    git(shop, "merge", "-q", "worktree-fix")
    found = losses(vm, FIX)
    assert (found.kept, found.unmerged) == (0, 0)
    assert not found.merged  # for what isn't committed
    # Commits on no branch go with it.
    git(there, "checkout", "-q", "--detach")
    commit(there, "loose")
    assert losses(vm, FIX).commits == 1


def test_a_branch_that_was_pushed_is_not_merged_yet(vm, shop):
    add(vm, FIX)
    there = shop / ".claude/worktrees/fix"
    (there / "two.py").write_text("")
    commit(there, "two")
    git(shop, "update-ref", "refs/remotes/origin/worktree-fix", "worktree-fix")
    found = losses(vm, FIX)
    assert (found.kept, found.unmerged, found.merged) == (0, 1, False)
    # Into what the project has checked out, on a branch or not.
    git(shop, "checkout", "-q", "--detach", "worktree-fix")
    assert losses(vm, FIX) == Losses() and losses(vm, FIX).merged
    # A project without a commit has nothing merged.
    git(shop, "checkout", "-q", "--orphan", "empty")
    assert losses(vm, FIX) == Losses(unmerged=2, into="empty")


def test_says_that_it_is_locked_or_gone_or_no_worktree(vm, shop):
    add(vm, FIX)
    git(shop, "worktree", "lock", "--reason", "an agent works here", ".claude/worktrees/fix")
    assert losses(vm, FIX).locked == "an agent works here"
    (shop / ".claude/worktrees/plain").mkdir()
    git(shop, "clone", "-q", ".", ".claude/worktrees/clone")
    for name, status in (("plain", NO_WORKTREE), ("clone", NO_WORKTREE), ("no", GONE)):
        command = worktrees.losses_command(Worktree("work/shop", name), [])
        assert run(vm, command).returncode == status, name


def test_deletes_it_with_its_merged_branch(vm, shop):
    add(vm, FIX)
    answer = run(vm, worktrees.remove_command(FIX, [], False))
    assert (answer.returncode, answer.stdout) == (0, b"")
    assert not (shop / ".claude/worktrees/fix").exists()
    assert branches(shop) == ["master"]


def test_deletes_files_only_if_forced_and_keeps_a_branch_that_is_not_merged(vm, shop):
    add(vm, FIX)
    there = shop / ".claude/worktrees/fix"
    (there / "two.py").write_text("")
    commit(there, "two")
    (there / "new.py").write_text("")
    answer = run(vm, worktrees.remove_command(FIX, [], False))
    assert answer.returncode == 1 and b"contains modified or untracked files" in answer.stderr
    assert (there / "new.py").exists()
    answer = run(vm, worktrees.remove_command(FIX, [], True))
    assert (answer.returncode, answer.stdout) == (0, b"kept\n")
    assert not there.exists()
    # The same name takes the branch up again, with its commits.
    add(vm, FIX)
    assert (there / "two.py").exists()


def test_one_deleted_by_hand_is_taken_off_gits_list_or_made_anew(vm, shop):
    for again in (False, True):
        add(vm, FIX)
        shutil.rmtree(shop / ".claude/worktrees/fix")
        if again:
            add(vm, FIX)
            assert (shop / ".claude/worktrees/fix/shop.py").exists()
        else:
            assert run(vm, worktrees.remove_command(FIX, [], False)).returncode == 0
            assert "fix" not in git(shop, "worktree", "list")
            assert branches(shop) == ["master"]


def test_a_worktree_with_submodules_goes_only_if_forced(vm, shop):
    git(shop, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},lib")
    git(shop, "commit", "-q", "-m", "a submodule")
    add(vm, FIX)
    found = losses(vm, FIX)
    assert found.submodules and found.forced
    assert run(vm, worktrees.remove_command(FIX, [], True)).returncode == 0
