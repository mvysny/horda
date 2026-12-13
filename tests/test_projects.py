import shutil
import subprocess

import pytest

from horda.config import VM
from horda.projects import LIST_COMMAND, Project, parse

WEB = VM("web", "web")


def test_finds_by_part_of_the_name():
    shop = Project(WEB, "/home/dev/work/shop-api")
    assert shop.matches("")
    assert shop.matches(" API ")
    assert not shop.matches("work")


def test_survives_any_folder_name():
    assert parse(WEB, b"/w/two\nlines\0/w/not-utf8-\xff\0") == [
        Project(WEB, "/w/two\nlines"),
        Project(WEB, "/w/not-utf8-\N{REPLACEMENT CHARACTER}"),
    ]


@pytest.mark.parametrize("shell", ["bash", "fish"])
def test_lists_repositories_in_either_shell(tmp_path, shell):
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    for folder in ("work/shop/.git", "work/team/api/.git", "work/notes", "other/.git"):
        (tmp_path / folder).mkdir(parents=True)
    command = [shell, "-c", LIST_COMMAND]
    output = subprocess.run(command, env={"HOME": str(tmp_path)}, capture_output=True, check=True)
    assert {p.path for p in parse(WEB, output.stdout)} == {
        f"{tmp_path}/work/shop",
        f"{tmp_path}/work/team/api",
    }
