# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget or by Horda's
own, with pyte (D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662,
the last commit before the move.

1. The preferences' Terminal tab, as GTK's had it: a preview, the font among the monospace ones,
   and the list of colours with its search; and GTK's tests of them, in
   `test_terminal_tab.py` at c713662: the colours, a theme that is gone or can't be kept, the
   font.
2. `QTermView`, as `TerminalView` has it: the theme's cursor and selection colours.
3. The tests of `test_terminal_tab.py` run against both drawings; today they run against Horda's
   own, and `test_qterm_view.py` has a few of qtermwidget's.
4. What D_terminal_tmux and R_vte say of VTE, rewritten for qtermwidget and pyte.

To see on the laptop: lazygit's diff scrolled with the touchpad, a long Claude Code chat, an input
method and dead keys, a display scaled up; in both drawings.
