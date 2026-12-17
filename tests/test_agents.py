"""The agents' tabs, in the whole window: C and O in Alt+A's menu, and Claude Code or OpenCode in
the VM that each opens; and a terminal where an agent says it runs. See D_agent_tabs."""

from dataclasses import dataclass
from pathlib import Path

import pytest

from horda.shell import Program
from horda.ui.window import Window, agent_icon, terminal_icon
from tests.boxes import Boxes
from tests.desktop import Desktop, wait_until
from tests.test_terminal_tab import report
from tests.window import (
    button,
    close,
    labels,
    menu,
    open_folder,
    page,
    prompted,
    tab,
    tab_order,
    terminal,
)


@dataclass(frozen=True)
class Agent:
    program: Program
    key: str
    """Its key in Alt+A's menu."""
    sign: str
    """Before its folder in `tab_order`."""
    title: str
    app: str
    """What it calls itself when it says what it does."""

    @property
    def word(self) -> str:
        return self.program.value


AGENTS = [
    Agent(Program.CLAUDE, "c", "✳", "Claude Code", "claude-code"),
    Agent(Program.OPENCODE, "o", "▢", "OpenCode", "opencode"),
]


@pytest.fixture(params=AGENTS, ids=lambda agent: agent.word)
def agent(request: pytest.FixtureRequest) -> Agent:
    return request.param


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")


def open_agent(window: Window, desktop: Desktop, agent: Agent) -> None:
    """Alt+A and then its key, as a hand types them: held until the menu opens, see
    Desktop.press."""
    desktop.press("Alt+a", until=lambda: menu(window))
    desktop.press(agent.key)


def started(vm: Path, agent: Agent) -> list[list[str]]:
    """Where each stand-in for the agent started, its mark and its process number, a list each;
    empty before one did."""
    said = vm / agent.word
    return [line.split() for line in said.read_text().splitlines()] if said.exists() else []


def sessions(boxes: Boxes, vm: Path) -> list[str]:
    return boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()


def test_its_key_in_the_menu_opens_it_in_the_folder_another_each_time_before_the_terminals(
    boxes, open_window, desktop, code_server, agent
):
    vm = boxes.vm("local", "web", "work/shop")
    boxes.add_program(vm, agent.word)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_agent(window, desktop, agent)
    mine = f"{agent.sign} shop"
    wait_until(lambda: tab_order(window) == ["Projects", "shop", f"[{mine}]"])
    wait_until(lambda: f"{agent.word} in shop" in terminal(window))
    ((folder, mark, pid),) = started(vm, agent)
    assert folder == str(vm / "home/work/shop")
    shown = window.tabs.selected()
    assert shown is not None and shown.tooltip == f"web · ~/work/shop · {agent.title}"
    assert shown.icon is agent_icon(agent.program)
    # The agent itself is the session's program, with no shell around it, and the session is
    # marked as the agent's.
    assert boxes.tmux_in(vm, "list-panes", "-a", "-F", "#{pane_pid}").split() == [pid]
    assert sessions(boxes, vm) == [f"horda-{agent.word}-{mark}"]
    # A terminal from it comes after it, and another from that terminal before it.
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[1:] == ["shop", mine, "[>_ shop]"])
    wait_until(lambda: prompted(window))
    open_agent(window, desktop, agent)
    wait_until(lambda: tab_order(window)[1:] == ["shop", mine, f"[{mine}]", ">_ shop"])
    wait_until(lambda: len(started(vm, agent)) == 2)
    # Its end closes its tab, as Ctrl+D ends either; the tab after it is shown.
    wait_until(lambda: f"{agent.word} in shop" in terminal(window))
    desktop.press("Ctrl+d")
    wait_until(lambda: tab_order(window)[1:] == ["shop", mine, "[>_ shop]"])
    assert len(sessions(boxes, vm)) == 2


def test_the_agents_tabs_come_together_in_the_order_they_opened(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop", claude=True)
    boxes.add_program(vm, "opencode")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    claude, opencode = AGENTS
    for each, count in [(opencode, 1), (claude, 2), (opencode, 3)]:
        open_agent(window, desktop, each)
        wait_until(lambda count=count: len(tab_order(window)) == 2 + count)
        wait_until(lambda each=each: f"{each.word} in shop" in terminal(window))
    assert tab_order(window)[1:] == ["shop", "▢ shop", "✳ shop", "[▢ shop]"]


def test_says_when_the_vm_has_none_and_tries_again(boxes, open_window, desktop, code_server, agent):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_agent(window, desktop, agent)
    said = f"web has no {agent.word} where its login shell looks."
    wait_until(lambda: said in labels(window))
    assert tab_order(window) == ["Projects", "shop", f"[{agent.sign} shop]"]
    assert boxes.tmux_in(vm, "list-sessions") == ""
    boxes.add_program(vm, agent.word)
    button(window, "Try again").click()
    wait_until(lambda: f"{agent.word} in shop" in terminal(window))
    wait_until(lambda: f"has no {agent.word}" not in labels(window))


def test_its_tab_is_its_again_once_horda_starts_again(
    boxes, open_window, desktop, code_server, agent
):
    vm = boxes.vm("local", "web", "work/shop")
    boxes.add_program(vm, agent.word)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_agent(window, desktop, agent)
    wait_until(lambda: f"{agent.word} in shop" in terminal(window))
    close(window)
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", f"{agent.sign} shop"], 10)
    assert len(started(vm, agent)) == 1


def test_a_terminal_has_an_agents_icon_while_the_agent_says_it_runs_there(
    boxes, open_window, desktop, code_server
):
    """As an agent started by hand does, with OSC 7501; a program's name only picks one of Horda's
    own icons. See D_agent_tabs and D_program_status."""
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shown = tab(window, ">_ shop")
    assert shown.page.icon is terminal_icon()
    report(boxes, vm, "state=idle:app=make", 1)
    wait_until(lambda: "\nreported:1" in terminal(window))
    assert shown.page.icon is terminal_icon()
    for count, each in enumerate(AGENTS, 2):
        report(boxes, vm, f"state=working:app={each.app}", count)
        wait_until(lambda each=each: shown.page.icon is agent_icon(each.program))
    assert shown.status == "working"
    report(boxes, vm, "state=clear", 9)
    wait_until(lambda: shown.page.icon is terminal_icon())
