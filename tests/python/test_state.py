from dataclasses import replace

import pytest

from horda.first_tab import FirstTab, Kind
from horda.hosts import at
from horda.recent import Opened
from horda.state import Saved, StateError, read, rename_older, update


def change(path, **changes):
    update(path, lambda saved: replace(saved, **changes))


def test_remembers_the_hosts_in_order(tmp_path):
    path = tmp_path / "horda" / "state.json"
    assert read(path).hosts == []
    change(path, hosts=[at("tower"), at("attic:8500")])
    assert read(path).hosts == [at("tower"), at("attic:8500")]
    assert [file.name for file in path.parent.iterdir()] == ["state.json"]


def test_remembers_the_ports_the_colours_the_zoom_the_theme_the_font_the_recent_and_the_hosts(
    tmp_path,
):
    path = tmp_path / "state.json"
    assert read(path) == Saved()
    assert (read(path).zoom, read(path).theme, read(path).font) == (1, None, None)
    change(path, ports={"0-web@attic": 20001})
    change(path, colours={"0-web@attic": "#3584e4"})
    change(path, zoom=1.33)
    change(path, theme="catppuccin_mocha")
    change(path, font="DejaVu Sans Mono 13")
    change(path, recent=[Opened("0-web@attic", "work/shop")])
    change(path, hosts=[at("tower")])
    change(path, ports={"0-web@attic": 20001, "0-phone@tower": 20002})
    change(path, colours={"0-web@attic": "#3584e4", "0-phone@tower": None})
    change(path, recent=[Opened("0-phone@tower", "work/app"), Opened("0-web@attic", "work/shop")])
    assert read(path) == Saved(
        hosts=[at("tower")],
        ports={"0-web@attic": 20001, "0-phone@tower": 20002},
        colours={"0-web@attic": "#3584e4", "0-phone@tower": None},
        zoom=1.33,
        theme="catppuccin_mocha",
        font="DejaVu Sans Mono 13",
        recent=[Opened("0-phone@tower", "work/app"), Opened("0-web@attic", "work/shop")],
    )


def test_the_vms_of_an_older_hordas_own_computer_are_localhosts(tmp_path):
    """The client machine was no host then, and its VMs' ids had none. They keep their colours, and
    their ports, so their pages keep their layout, once `localhost` is added."""
    path = tmp_path / "state.json"
    path.write_text(
        '{"hosts": [], "ports": {"0-web": 20001, "0-web@tower": 20002},'
        ' "colours": {"0-web": null}, "recent": [{"vm": "0-web", "path": "work/shop"}]}'
    )
    saved = read(path)
    assert saved.ports == {"0-web@localhost": 20001, "0-web@tower": 20002}
    assert saved.colours == {"0-web@localhost": None}
    assert saved.recent == [Opened("0-web@localhost", "work/shop")]


def test_a_hosts_user_from_an_older_horda_is_left_out(tmp_path):
    """Horda logs in as the Gateway's user, whoever it was before."""
    path = tmp_path / "state.json"
    path.write_text('{"hosts": ["dev@tower", "attic", "tower", "dev@cellar:8500"]}')
    assert read(path).hosts == [at("tower"), at("attic"), at("cellar:8500")]


def test_the_hosts_of_an_older_horda_which_called_them_boxes(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"boxes": ["tower", "attic"], "zoom": 1.5}')
    assert read(path) == Saved(hosts=[at("tower"), at("attic")], zoom=1.5)
    change(path, zoom=1.1)
    assert read(path) == Saved(hosts=[at("tower"), at("attic")], zoom=1.1)
    assert '"boxes"' not in path.read_text()


def test_the_vms_of_a_host_that_had_a_user_or_capitals_keep_what_they_had(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(
        '{"hosts": ["dev@Tower", "tower"], "ports": {"0-web@dev@Tower": 20001},'
        ' "colours": {"0-web@dev@Tower": "#3584e4", "0-app@dev@cellar:8500": null},'
        ' "recent": [{"vm": "0-web@dev@Tower", "path": "shop"}, {"vm": "0-web@tower",'
        ' "path": "shop"}, {"vm": "0-web@tower", "path": "app"}]}'
    )
    saved = read(path)
    assert saved.hosts == [at("tower")]
    assert saved.ports == {"0-web@tower": 20001}
    assert saved.colours == {"0-web@tower": "#3584e4", "0-app@cellar:8500": None}
    assert saved.recent == [Opened("0-web@tower", "shop"), Opened("0-web@tower", "app")]


def test_what_is_kept_in_a_folder_for_each_vm_goes_to_its_id_of_now(tmp_path):
    for name in ("0-web", "0-app@dev@Tower", "0-old", "0-old@localhost", "0-new@tower"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "was").write_text(name)
    rename_older(tmp_path)
    rename_older(tmp_path / "none")
    assert {each.name: (each / "was").read_text() for each in tmp_path.iterdir()} == {
        "0-web@localhost": "0-web",
        "0-app@tower": "0-app@dev@Tower",
        "0-old": "0-old",
        "0-old@localhost": "0-old@localhost",
        "0-new@tower": "0-new@tower",
    }


def test_each_read_without_a_file_gives_lists_of_its_own(tmp_path):
    """Window adds a port to the ports it read, and Colours a colour to the colours."""
    path = tmp_path / "state.json"
    read(path).ports["0-web"] = 20001
    read(path).colours["0-web"] = "#3584e4"
    assert read(path) == Saved()


def test_a_recent_folders_digit_from_an_older_horda_is_left_out(tmp_path):
    """Alt and a digit went to a folder that Recent gave it, which the file kept beside it."""
    path = tmp_path / "state.json"
    path.write_text('{"hosts": [], "recent": [{"vm": "0-web", "path": "work/shop", "digit": 1}]}')
    assert read(path).recent == [Opened("0-web@localhost", "work/shop")]
    change(path, zoom=1.1)
    assert '"digit"' not in path.read_text()


def test_remembers_what_a_project_opens_with(tmp_path):
    path = tmp_path / "state.json"
    assert FirstTab(path).kind is Kind.IDE
    FirstTab(path).set_kind(Kind.CLAUDE)
    change(path, hosts=[at("tower")])
    assert (FirstTab(path).kind, read(path).hosts) == (Kind.CLAUDE, [at("tower")])
    # One that only a later Horda knows.
    change(path, first_tab="telepathy")
    assert FirstTab(path).kind is Kind.IDE


def test_remembers_whether_the_pages_are_drawn_with_the_gpu(tmp_path):
    path = tmp_path / "state.json"
    assert read(path).pages_use_gpu is True
    change(path, pages_use_gpu=False)
    change(path, hosts=[at("tower")])
    assert read(path).pages_use_gpu is False
    change(path, pages_use_gpu=True)
    assert (read(path).pages_use_gpu, read(path).hosts) == (True, [at("tower")])


def test_remembers_whether_the_tabs_are_collapsed(tmp_path):
    """0.2's file says nothing of it."""
    path = tmp_path / "state.json"
    path.write_text('{"hosts": ["tower"]}')
    assert read(path).tabs_collapsed is False
    change(path, tabs_collapsed=True)
    assert (read(path).tabs_collapsed, read(path).hosts) == (True, [at("tower")])


def test_remembers_how_wide_the_tabs_are(tmp_path):
    """0.2's file says nothing of it."""
    path = tmp_path / "state.json"
    path.write_text('{"hosts": ["tower"]}')
    assert read(path).tabs_width == 250
    change(path, tabs_width=410)
    assert (read(path).tabs_width, read(path).hosts) == (410, [at("tower")])


def test_remembers_whether_ctrl_tab_changes_the_tabs(tmp_path):
    path = tmp_path / "state.json"
    assert read(path).ctrl_tab_changes_tabs is False
    change(path, ctrl_tab_changes_tabs=True)
    change(path, hosts=[at("tower")])
    assert read(path).ctrl_tab_changes_tabs is True
    change(path, ctrl_tab_changes_tabs=False)
    assert (read(path).ctrl_tab_changes_tabs, read(path).hosts) == (False, [at("tower")])


def test_remembers_whether_a_bell_shows_a_notification_and_a_critical_one(tmp_path):
    path = tmp_path / "state.json"
    assert (read(path).notify_of_bells, read(path).bell_notices_critical) == (True, False)
    change(path, notify_of_bells=False)
    change(path, bell_notices_critical=True)
    change(path, hosts=[at("tower")])
    assert (read(path).notify_of_bells, read(path).bell_notices_critical) == (False, True)
    change(path, notify_of_bells=True)
    change(path, bell_notices_critical=False)
    saved = read(path)
    assert (saved.notify_of_bells, saved.bell_notices_critical, saved.hosts) == (
        True,
        False,
        [at("tower")],
    )


@pytest.mark.parametrize(
    "switch", ["arrows_move_tabs", "arrows_change_tabs", "only_clean_networks"]
)
def test_forgets_the_switches_that_are_gone(tmp_path, switch):
    """Moving the tabs is gone, Alt with the arrows changes them without a switch, and each host's
    Gateway decides about its networks: an older Horda's switch for any is left behind."""
    path = tmp_path / "state.json"
    path.write_text(f'{{"hosts": [], "{switch}": true}}')
    change(path, ctrl_tab_changes_tabs=True)
    assert switch not in path.read_text()


def test_reads_the_first_version_which_had_no_ports_colours_zoom_theme_font_nor_recent(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"hosts": ["tower"]}')
    assert read(path) == Saved(hosts=[at("tower")])
    assert read(path).pages_use_gpu is True
    assert (read(path).notify_of_bells, read(path).bell_notices_critical) == (True, False)


def test_a_zoom_written_by_hand_may_be_a_whole_number(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"hosts": [], "zoom": 2}')
    assert read(path).zoom == 2


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        '{"hosts": 3}',
        '{"hosts": [3]}',
        '{"hosts": [";"]}',
        '{"hosts": [], "ports": []}',
        '{"hosts": [], "ports": {"0-web": "20001"}}',
        '{"hosts": [], "colours": []}',
        '{"hosts": [], "colours": {"0-web": "red"}}',
        '{"hosts": [], "colours": {"0-web": "#3584E4"}}',
        '{"hosts": [], "colours": {"0-web": 3}}',
        '{"hosts": [], "zoom": "1.1"}',
        '{"hosts": [], "zoom": true}',
        '{"hosts": [], "zoom": 0}',
        '{"hosts": [], "zoom": -1.1}',
        '{"hosts": [], "zoom": NaN}',
        '{"hosts": [], "zoom": Infinity}',
        '{"hosts": [], "theme": 3}',
        '{"hosts": [], "theme": ["catppuccin_latte"]}',
        '{"hosts": [], "font": 11}',
        '{"hosts": [], "font": {"family": "DejaVu Sans Mono"}}',
        '{"hosts": [], "first_tab": 3}',
        '{"hosts": [], "first_tab": null}',
        '{"hosts": [], "recent": 3}',
        '{"hosts": [], "recent": ["0-web"]}',
        '{"hosts": [], "recent": [{"vm": "0-web"}]}',
        '{"hosts": [], "recent": [{"vm": "0-web", "path": 3}]}',
        '{"hosts": [], "recent": [{"vm": null, "path": "work/shop"}]}',
        '{"hosts": [], "pages_use_gpu": "no"}',
        '{"hosts": [], "pages_use_gpu": 0}',
        '{"hosts": [], "ctrl_tab_changes_tabs": "yes"}',
        '{"hosts": [], "ctrl_tab_changes_tabs": 1}',
        '{"hosts": [], "tabs_width": "250"}',
        '{"hosts": [], "tabs_width": 250.5}',
        '{"hosts": [], "tabs_width": true}',
        '{"hosts": [], "tabs_width": 0}',
        '{"hosts": [], "tabs_width": -250}',
        '{"hosts": [], "tabs_width": null}',
        '{"hosts": [], "notify_of_bells": "yes"}',
        '{"hosts": [], "bell_notices_critical": 1}',
    ],
)
def test_says_which_file_is_broken(tmp_path, text):
    path = tmp_path / "state.json"
    path.write_text(text)
    with pytest.raises(StateError, match=r"Can't read .*state\.json"):
        read(path)
