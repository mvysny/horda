import re

import pytest

from horda import themes
from horda.themes import DEFAULT, ids, read


def test_every_theme_has_the_colours_of_a_terminal():
    found = ids()
    assert len(found) == 180
    for theme_id in found:
        theme = read(theme_id)
        assert len(theme.palette) == 16
        given = (theme.cursor, theme.cursor_text, theme.selection, theme.selection_text)
        for colour in (theme.foreground, theme.background, *theme.palette, *given):
            assert colour is None or re.fullmatch("#[0-9a-f]{6}", colour), theme_id


def test_the_default_is_catppuccin_latte():
    theme = read(DEFAULT)
    assert theme.name == "Catppuccin Latte"
    assert (theme.foreground, theme.background) == ("#4c4f69", "#eff1f5")
    assert theme.palette[:2] == ("#5c5f77", "#d20f39")
    assert theme.palette[8:10] == ("#6c6f85", "#d20f39")
    assert (theme.cursor, theme.cursor_text) == ("#dc8a78", "#eff1f5")
    assert (theme.selection, theme.selection_text) == ("#dc8a78", "#eff1f5")


def test_names_are_words_and_come_in_their_order_whatever_the_case():
    assert read("github_light_high_contrast").name == "Github Light High Contrast"
    assert read("12-bit_rainbow").name == "12 Bit Rainbow"
    assert read("Cobalt2").name == "Cobalt2"
    found = ids()
    assert found[0] == "12-bit_rainbow"
    assert found.index("citylights") < found.index("Cobalt2") < found.index("cyber_punk_neon")


def test_a_colour_left_out_is_its_twins():
    doom = read("doom_one")
    assert doom.palette[8:] == doom.palette[:8]
    assert read("citylights").palette[3] == read("citylights").palette[11] == "#ebbf83"


def test_without_colours_for_the_cursor_or_the_selection_the_terminal_swaps_the_cells_own():
    owl = read("night_owl")
    assert (owl.cursor, owl.cursor_text) == (None, None)
    aura = read("aura")
    assert (aura.selection, aura.selection_text) == ("#29263c", None)
    plain = read("gnome_terminal")
    assert (plain.cursor, plain.selection) == (None, None)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "colors = 3",
        "[colors.normal]\nblack = '#000000'",
        "[colors.primary]\nbackground = '#ffffff'\nforeground = 'black'",
        "[colors.primary]\nbackground = '#ffffff'\nforeground = '#000000'\n[colors.normal]",
        "[colors.primary]\nbackground = '#fff'\nforeground = '#000000'",
        "not toml",
    ],
)
def test_says_which_file_is_no_theme(tmp_path, monkeypatch, text):
    monkeypatch.setattr(themes, "FOLDER", tmp_path)
    (tmp_path / "broken.toml").write_text(text)
    with pytest.raises(ValueError, match=r"broken\.toml is no theme"):
        read("broken")
