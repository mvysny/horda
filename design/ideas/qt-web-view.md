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

- `Q_terminals`: VTE is GTK's alone, and qtermwidget has no Python bindings in Fedora or Ubuntu
  (R_qt_webengine). What the terminals need beyond a widget stayed on the branch: the tmux
  sessions (`horda/shell.py`, `horda/tmux.conf`), `ssh.login`, the connection that a VM's
  terminals share (`horda/master.py`), the themes and the font, and waking from a suspend.
  - The owner's choice, 2026-12-16, in the branch `qt-terminals`: a widget
    of Horda's own that paints pyte's screen, `python3-pyte` in both distributions. tmux keeps
    the scrollback, copy mode and the wheel, so the terminal shows one screen, all that pyte has.
    The VMs need nothing new, and master's tab carries over but for the drawing.
  - pyte proved slow, 2026-12-16: lazygit's diff, scrolled quickly, took a whole core. The owner's
    fallback, qtermwidget, draws the terminals since, by default, reached through ctypes with
    nothing built; pyte stays, a switch in the preferences (D_qtermwidget, R_qtermwidget).
  - Also weighed: ttyd in each VM, the terminal a web tab like code-server's, xterm.js drawn by
    Chromium; every VM would need ttyd and one more forward, and master's connecting again would
    be rebuilt around a page. xterm.js in a page of Horda's own: not in Fedora, and a bundle
    copied in can't be read before it runs.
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
   side bar's "…" menus and the scroll bars of Why, and the touchpad. Merged into master,
   2026-12-16 (#7).
3. Still open once it merged: `Q_terminals` and `Q_updates`.
4. `Q_terminals` in `qt-terminals`, off master. GTK's terminals are at c713662, the last commit
   before the merge:
   1. Done, 2026-12-16, the spike: `horda/terminal.py`, a program in a pty and pyte's screen with
      what tmux needs that pyte lacks (R_pyte, R_pty); `horda/ui/terminal_view.py`, which paints
      it and makes keys and the mouse into xterm's bytes. Its screen is tmux's, cell for cell,
      in the tests and after vim, htop and less. Tried on the dev box, 2026-12-16, offscreen with
      Ubuntu's pyte 0.8.0 and tmux 3.6, over ssh: fish, vim, htop, a flood, a resize, Claude
      Code's first screen. To see on a screen, in a terminal tab: a long Claude Code chat;
      typing, dead keys and an input method; the touchpad in tmux; a display scaled up.
   2. Done, 2026-12-16, the tab, as GTK's: `TerminalTab` with its banner, connecting again and
      ending the session; Alt+T, Alt+A and G for lazygit, Alt+I, a tab for each session at start;
      zoom. With GTK's tests, `test_terminal_tab.py`, `test_lazygit.py` and the terminals in
      `test_real_ssh.py`, but those of the colours and the font, which come with the preferences.
      A page's `closing` lets a terminal end its session before its tab goes, `Banner` is the
      code tab's and the terminal's.
   3. The preferences' Terminal tab back as GTK's: the preview, the font among the
      monospace ones, and the list of colours with its search; and GTK's tests of them.
   4. Done, 2026-12-16, in the branch `faster-terminal`: `QTermView`, qtermwidget's, beside
      `TerminalView`, the same to `TerminalTab`; a `Program` of `horda.terminal` runs ssh for both.
      Still to do for it, as `TerminalView` has it: the theme's cursor and selection colours; the
      address under the pointer underlined while Shift is held, and a link opened as the button is
      let go; the wheel off tmux, which qtermwidget makes Up and Down keys; and the tests of
      `test_terminal_tab.py` run against both. To see on the laptop: lazygit's diff scrolled with
      the touchpad, a long Claude Code chat, an input method.
   5. Then `Q_terminals` becomes a `D_` entry beside D_qtermwidget, and what D_terminal_tmux and
      R_vte say of VTE is rewritten for qtermwidget and pyte.
