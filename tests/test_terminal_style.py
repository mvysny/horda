from dataclasses import replace

from horda import state
from horda.terminal_style import TerminalStyle, desktop_font
from horda.themes import DEFAULT, read


def test_keeps_the_theme_and_the_font_that_the_user_picks(tmp_path):
    path = tmp_path / "state.json"
    seen: list[tuple[str, str]] = []
    style = TerminalStyle(path, lambda: seen.append((style.theme.id, style.font)))
    # GNOME's font, as its settings have it here: their own default, which Fedora's "Adwaita Mono
    # 11" is, and Ubuntu's "Ubuntu Sans Mono 11".
    assert (style.theme.id, style.font) == (DEFAULT, desktop_font())
    assert desktop_font().endswith(" 11")
    style.set_font("DejaVu Sans Mono 13")
    style.set_theme(read("zenburn"))
    style.set_font("DejaVu Sans Mono 13")
    assert seen == [(DEFAULT, "DejaVu Sans Mono 13"), ("zenburn", "DejaVu Sans Mono 13")]
    again = TerminalStyle(path, lambda: None)
    assert (again.theme.id, again.font) == ("zenburn", "DejaVu Sans Mono 13")


def test_a_theme_that_an_update_took_away_is_the_default_again(tmp_path):
    path = tmp_path / "state.json"
    state.update(path, lambda saved: replace(saved, theme="gone"))
    assert TerminalStyle(path, lambda: None).theme.id == DEFAULT
