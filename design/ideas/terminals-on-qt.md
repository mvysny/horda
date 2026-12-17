# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget or by Horda's
own, with pyte (D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662,
the last commit before the move.

1. `QTermView`, as `TerminalView` has it: the theme's cursor and selection colours. The Konsole
   colour scheme that `qterm_view.colour_scheme` writes has neither.
2. The tests of `test_terminal_tab.py` run against both drawings; today they run against Horda's
   own, and `test_qterm_view.py` has a few of qtermwidget's. The colours and the font of the
   preferences among them: `background` reads a pixel of Horda's own.
3. What D_terminal_tmux and R_vte say of VTE, rewritten for qtermwidget and pyte.

To see on the laptop: lazygit's diff scrolled with the touchpad, a long Claude Code chat, an input
method and dead keys, a display scaled up; in both drawings. The preferences' Terminal tab: a font
whose family the list doesn't have, as GNOME's `Monospace`, and a theme picked while qtermwidget
draws the terminals.
