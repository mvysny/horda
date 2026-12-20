# What is left of the paths in a terminal

Shift and a click on a path from the root or from `~/` opens the file in the IDE tab of the
terminal's group, see `D_open_paths`.

## Open

- `Q_relative`: `horda/links.py:12` is what compilers, grep and Claude Code print most. The folder
  that the pane is in now is a good guess, tmux's `pane_current_path`, then the project's; and the
  VM says whether the file is there. But far more text looks like one, `and/or` above all.
- `Q_longest`: code-server should prefer, among the windows that match, the one with the longest
  folder. A change for upstream, `getCandidatesForFile`, which would make `find_window` short.
- `Q_underline`: qtermwidget underlines the addresses that it finds, and Horda's paths only change
  the pointer. Worth a line that Horda draws over it?
