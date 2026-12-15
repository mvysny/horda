# Qt's web view, in place of WebKit

Qt WebEngine is Chromium inside, the engine VS Code is made for, as Electron is Chromium too.

## Why

Seen in code tabs, 2026-12-15. While WebKit draws the pages with the GPU, as it does unless the
preferences' "Draw pages with the GPU" is off (R_webkit_gpu):

- The GPU's memory fills up: TTM's pool grows by GBs in a few hours.
- The page stutters, and a long chat with Claude Code gets slower.
- A click on a link in Claude Code's view scrolls the view instead of opening the link.

With the GPU off, all three go and the page feels quicker, but the processor draws every page.
With the GPU or without (R_webkit_code_server):

- The "…" menus of the side bar's sections, as of Source Control's Changes, are cut off: VS Code's
  CSS, which meets a gap in WebKit, on vscode.dev in Safari's engine as well.
  `"workbench.experimental.modernUI": false` in code-server's settings shows them whole.
- Scroll bars show up where there should be none, in tooltips and elsewhere.

The owner's conclusion, 2026-12-15: glitches like these come with WebKitGTK, the engine that VS
Code is least tried in. VS Code for the Web supports Chrome, Edge, Firefox and Safari
(R_webkit_code_server); Qt WebEngine is Chromium, which draws with the GPU, as VS Code does every
day in Electron. No more measuring of WebKit.

## What it would take

A Qt view can't sit in a tab of a GTK window, so Horda's whole window would be Qt: the title bar,
Alt+A's menu, Projects, the preferences, and the terminals (R_qt_webengine). That rules out a
setting that switches engines: it would be two Hordas to read, test and keep alike. The owner's
answer, 2026-12-15, was at first to stay with GTK 4; later that day, after the glitches above, a
port in the branch `qt-webengine`, and if Qt works, Horda moves to it.

- `Q_terminals`: VTE is GTK's alone, and qtermwidget has no Python bindings in Fedora or Ubuntu.
  Write bindings? Draw the terminals in a page? What the terminals need beyond a widget stays on
  the branch: the tmux sessions (`horda/shell.py`, `horda/tmux.conf`), `ssh.login`, the connection
  that a VM's terminals share (`horda/master.py`), the themes and the font, and waking from a
  suspend.
- `Q_updates`: Qt WebEngine's Chromium is said to trail Chromium's own by months, with security
  fixes brought back by Qt; how far, and how Fedora's updates follow. The page engine is where a VM
  could reach the host, so this weighs most.
- Ruby has Qt WebEngine only through one maintainer's gems from RubyGems (R_qt_webengine), not
  through the distributions' packages.

## Plan

1. Done, 2026-12-15: WebKit with "Draw pages with the GPU" off; see Why.
2. The port, in the branch `qt-webengine`, which the owner works in to see whether Qt holds up.
   Done, 2026-12-15: the window in PySide6, each code tab a `QWebEngineView` with a profile per
   VM, no terminals, no lazygit; the gate is green. What Qt needed is in R_qt_webengine, and the
   touchpad, which Qt WebEngine scrolled 6 times too far, in R_touchpad_scrolling. To see on the
   laptop: a long Claude Code chat, the GPU's pool over a run like WebKit's (R_gpu_memory), the
   side bar's "…" menus and the scroll bars of Why, and the touchpad.
3. Before it merges: `Q_terminals` and `Q_updates`.
