"""S in Alt+T's menu, in the whole window: the VM's folder of skills, opened as a project. See
D_skills."""

import pytest

from horda import skills
from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until
from tests.support.window import (
    focus,
    labels,
    menu,
    menu_closed,
    open_folder,
    open_menu,
    page,
    row,
    rows,
    tab_order,
    takes_keys,
)


def open_skills(window: Window, desktop: Desktop) -> None:
    """Alt+T and then S, as a hand types them: held until the menu opens, see Desktop.press."""
    open_menu(window, desktop)
    assert "Open Skills S" in menu(window)
    desktop.press("s")
    menu_closed(window)


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))


def test_s_in_the_menu_opens_the_skills_as_a_project_and_then_goes_back_to_it(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop", ".agents/skills", ".claude/skills"))
    window = open_window()
    open_shop(window, desktop)
    open_skills(window, desktop)
    # Claude Code's come first.
    wait_until(lambda: page(window) == "/home/.claude/skills:" and takes_keys(window))
    assert tab_order(window) == ["Projects", "shop", "[skills]"]
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    open_skills(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[skills]"])


def test_s_at_a_row_in_projects_opens_that_vm_s_skills_of_whichever_agent_has_some(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", ".agents/skills"))
    window = open_window()
    wait_until(lambda: rows(window).get("web", "").startswith("Running · "))
    open_menu(window, desktop)
    assert "Open Skills S (greyed)" in menu(window)  # in the search, there is no VM to ask
    desktop.press("Escape")
    menu_closed(window)
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "web"))
    open_skills(window, desktop)
    wait_until(lambda: page(window) == "/home/.agents/skills:")


def test_a_vm_without_skills_says_where_horda_looked(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_skills(window, desktop)
    wait_until(lambda: "No skills in web on tower: it has no ~/.claude/skills" in labels(window))
    assert tab_order(window) == ["Projects", "[shop]"]
    assert not (vm / "home/.claude").exists()


@pytest.mark.parametrize("said", [b"", b"/etc\n", b"../.claude/skills\n", b"\xff\n"])
def test_takes_no_folder_from_the_vm_but_one_it_asked_for(said):
    assert skills.found(said) is None
