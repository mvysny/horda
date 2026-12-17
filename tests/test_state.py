import pytest

from horda.boxes import at
from horda.recent import Opened
from horda.state import (
    StateError,
    arrows_change_tabs,
    bell_notices_critical,
    colours,
    font,
    load,
    notify_of_bells,
    only_clean,
    pages_use_gpu,
    ports,
    recent,
    save,
    save_arrows_change_tabs,
    save_bell_notices_critical,
    save_colours,
    save_font,
    save_notify_of_bells,
    save_only_clean,
    save_pages_use_gpu,
    save_ports,
    save_recent,
    save_theme,
    save_zoom,
    theme,
    zoom,
)


def test_remembers_the_boxes_in_order(tmp_path):
    path = tmp_path / "horda" / "state.json"
    assert load(path) == []
    save(path, [at("tower"), at("dev@attic")])
    assert load(path) == [at("tower"), at("dev@attic")]
    assert [file.name for file in path.parent.iterdir()] == ["state.json"]


def test_remembers_the_ports_the_colours_the_zoom_the_theme_the_font_the_recent_and_the_boxes(
    tmp_path,
):
    path = tmp_path / "state.json"
    assert (ports(path), colours(path), zoom(path), theme(path), font(path), recent(path)) == (
        {},
        {},
        1,
        None,
        None,
        [],
    )
    save_ports(path, {"0-web": 20001})
    save_colours(path, {"0-web": "#3584e4"})
    save_zoom(path, 1.33)
    save_theme(path, "catppuccin_mocha")
    save_font(path, "DejaVu Sans Mono 13")
    save_recent(path, [Opened("0-web", "work/shop")])
    save(path, [at("tower")])
    save_ports(path, {"0-web": 20001, "0-phone@tower": 20002})
    save_colours(path, {"0-web": "#3584e4", "0-phone@tower": None})
    save_recent(path, [Opened("0-phone@tower", "work/app"), Opened("0-web", "work/shop")])
    assert load(path) == [at("tower")]
    assert ports(path) == {"0-web": 20001, "0-phone@tower": 20002}
    assert colours(path) == {"0-web": "#3584e4", "0-phone@tower": None}
    assert zoom(path) == 1.33
    assert theme(path) == "catppuccin_mocha"
    assert font(path) == "DejaVu Sans Mono 13"
    assert recent(path) == [Opened("0-phone@tower", "work/app"), Opened("0-web", "work/shop")]


def test_a_recent_folders_digit_from_an_older_horda_is_left_out(tmp_path):
    """Alt and a digit went to a folder that Recent gave it, which the file kept beside it."""
    path = tmp_path / "state.json"
    path.write_text('{"boxes": [], "recent": [{"vm": "0-web", "path": "work/shop", "digit": 1}]}')
    assert recent(path) == [Opened("0-web", "work/shop")]
    save_zoom(path, 1.1)
    assert '"digit"' not in path.read_text()


def test_remembers_whether_horda_connects_only_to_vms_whose_network_is_clean(tmp_path):
    path = tmp_path / "state.json"
    assert only_clean(path) is False
    save_only_clean(path, True)
    save(path, [at("tower")])
    assert only_clean(path) is True
    save_only_clean(path, False)
    assert (only_clean(path), load(path)) == (False, [at("tower")])


def test_remembers_whether_the_pages_are_drawn_with_the_gpu(tmp_path):
    path = tmp_path / "state.json"
    assert pages_use_gpu(path) is True
    save_pages_use_gpu(path, False)
    save(path, [at("tower")])
    assert pages_use_gpu(path) is False
    save_pages_use_gpu(path, True)
    assert (pages_use_gpu(path), load(path)) == (True, [at("tower")])


def test_remembers_whether_alt_and_the_arrows_change_the_tabs(tmp_path):
    path = tmp_path / "state.json"
    assert arrows_change_tabs(path) is False
    save_arrows_change_tabs(path, True)
    save(path, [at("tower")])
    assert arrows_change_tabs(path) is True
    save_arrows_change_tabs(path, False)
    assert (arrows_change_tabs(path), load(path)) == (False, [at("tower")])


def test_remembers_whether_a_bell_shows_a_notification_and_a_critical_one(tmp_path):
    path = tmp_path / "state.json"
    assert (notify_of_bells(path), bell_notices_critical(path)) == (True, False)
    save_notify_of_bells(path, False)
    save_bell_notices_critical(path, True)
    save(path, [at("tower")])
    assert (notify_of_bells(path), bell_notices_critical(path)) == (False, True)
    save_notify_of_bells(path, True)
    save_bell_notices_critical(path, False)
    assert (notify_of_bells(path), bell_notices_critical(path), load(path)) == (
        True,
        False,
        [at("tower")],
    )


def test_forgets_the_switch_that_moved_the_tabs(tmp_path):
    """Moving the tabs is gone: the switch for it, which an older Horda saved, is left behind."""
    path = tmp_path / "state.json"
    path.write_text('{"boxes": [], "arrows_move_tabs": true}')
    save_arrows_change_tabs(path, True)
    assert "arrows_move_tabs" not in path.read_text()


def test_reads_the_first_version_which_had_no_ports_colours_zoom_theme_font_nor_recent(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"boxes": ["tower"]}')
    assert (load(path), ports(path), colours(path), zoom(path), theme(path), font(path)) == (
        [at("tower")],
        {},
        {},
        1,
        None,
        None,
    )
    assert recent(path) == []
    assert only_clean(path) is False
    assert pages_use_gpu(path) is True
    assert arrows_change_tabs(path) is False
    assert (notify_of_bells(path), bell_notices_critical(path)) == (True, False)


def test_a_zoom_written_by_hand_may_be_a_whole_number(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"boxes": [], "zoom": 2}')
    assert zoom(path) == 2


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        '{"boxes": 3}',
        '{"boxes": [3]}',
        '{"boxes": [";"]}',
        '{"boxes": [], "ports": []}',
        '{"boxes": [], "ports": {"0-web": "20001"}}',
        '{"boxes": [], "colours": []}',
        '{"boxes": [], "colours": {"0-web": "red"}}',
        '{"boxes": [], "colours": {"0-web": "#3584E4"}}',
        '{"boxes": [], "colours": {"0-web": 3}}',
        '{"boxes": [], "zoom": "1.1"}',
        '{"boxes": [], "zoom": true}',
        '{"boxes": [], "zoom": 0}',
        '{"boxes": [], "zoom": -1.1}',
        '{"boxes": [], "zoom": NaN}',
        '{"boxes": [], "zoom": Infinity}',
        '{"boxes": [], "theme": 3}',
        '{"boxes": [], "theme": ["catppuccin_latte"]}',
        '{"boxes": [], "font": 11}',
        '{"boxes": [], "font": {"family": "DejaVu Sans Mono"}}',
        '{"boxes": [], "recent": 3}',
        '{"boxes": [], "recent": ["0-web"]}',
        '{"boxes": [], "recent": [{"vm": "0-web"}]}',
        '{"boxes": [], "recent": [{"vm": "0-web", "path": 3}]}',
        '{"boxes": [], "recent": [{"vm": null, "path": "work/shop"}]}',
        '{"boxes": [], "only_clean_networks": "yes"}',
        '{"boxes": [], "only_clean_networks": 1}',
        '{"boxes": [], "pages_use_gpu": "no"}',
        '{"boxes": [], "pages_use_gpu": 0}',
        '{"boxes": [], "arrows_change_tabs": "yes"}',
        '{"boxes": [], "arrows_change_tabs": 1}',
        '{"boxes": [], "notify_of_bells": "yes"}',
        '{"boxes": [], "bell_notices_critical": 1}',
    ],
)
def test_says_which_file_is_broken(tmp_path, text):
    path = tmp_path / "state.json"
    path.write_text(text)
    with pytest.raises(StateError, match=r"Can't read .*state\.json"):
        load(path)
