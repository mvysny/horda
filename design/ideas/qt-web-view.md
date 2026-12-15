# Qt's web view, if WebKit turns out slow

Qt WebEngine is Chromium inside, the engine VS Code is made for, as Electron is Chromium too.

## Why

Seen in code tabs, 2026-12-15:

- Source Control, Changes, its "…" menu: the editor's pane covers it completely.
- A long chat with Claude Code seems to get slower.
- The GPU's memory fills up while Horda runs, see `gpu-memory.md`.

The first is VS Code's CSS meeting a gap in WebKit, not the GPU: where an engine has no
`overflow-clip-margin`, as WebKit hasn't, VS Code's new look rounds the side bar with a `clip-path`,
which cuts the menus of its sections' headers too, on vscode.dev in Safari's engine as well.
`"workbench.experimental.modernUI": false` in code-server's settings shows them whole
(R_webkit_code_server). Reported as https://github.com/microsoft/vscode/issues/353621 (2026-12-15).
Whether WebKit is to blame for the other two is open.

## What it would take

A Qt view can't sit in a tab of a GTK window, so Horda's whole window would be Qt: the title bar,
Alt+A's menu, Projects, the preferences, and the terminals (R_qt_webengine). That rules out a
setting that switches engines: it would be two Hordas to read, test and keep alike. The owner's
answer, 2026-12-15: stay with GTK 4 for now.

- `Q_terminals`: VTE is GTK's alone, and qtermwidget has no Python bindings in Fedora or Ubuntu.
  Write bindings? Draw the terminals in a page?
- `Q_updates`: Qt WebEngine's Chromium is said to trail Chromium's own by months, with security
  fixes brought back by Qt; how far, and how Fedora's updates follow. The page engine is where a VM
  could reach the host, so this weighs most.
- Ruby has Qt WebEngine only through one maintainer's gems from RubyGems (R_qt_webengine), not
  through the distributions' packages.

## Plan

1. A while with the preferences' "Draw pages with the GPU" off (R_webkit_gpu). If the GPU's memory
   stays low, the GPU drawing was to blame, not WebKit as such. The menu stayed cut off with it off
   (2026-12-15), as Why says.
2. Then the same code-server in qutebrowser, which is Qt WebEngine, through an ssh forward of
   code-server's port: a long Claude Code chat, and each process's GPU buffers as `gpu-memory.md`
   lists them.
3. Only if Qt WebEngine is clearly better: whether to move the whole window to Qt, after
   `Q_terminals` and `Q_updates`.
