# A touchpad scrolls the terminal far too fast

Two fingers on a touchpad scroll Horda's tabs many times as far as Thunderbird or Alacritty do.
GTK 4 gives a touchpad's scroll in pixels, and VTE and WebKitGTK both take each pixel for a click
of the wheel; see R_touchpad_scrolling for the numbers.

The code tabs are set right already: `code_tab.TOUCHPAD` rewrites a touchpad's `wheelDeltaY`,
which VS Code reads, and leaves the wheel's alone. What is left:

## The terminal

VTE 0.84.1 sends tmux a wheel event for every pixel, and tmux scrolls 5 lines for each: a 20 px
nudge scrolls 100 lines. VTE has the fix, dividing by the cell's height (vte#2720), on its 0.84
branch since 2026-12-05, after 0.84.3; Fedora 45 ships 0.84.1.

- **Wait for it.** Once Fedora's `vte291-gtk4` has it, nothing is left to do. Check with
  `Desktop.scroll(20)` over a terminal tab: tmux should get about one wheel event, not 20.
- **Or set it right in Horda until then.** A `Gtk.EventControllerScroll` on `TerminalTab`, in the
  capture phase, takes a touchpad's scroll (`get_unit()` is `SURFACE`) before VTE, adds up the
  pixels, and for every cell's height sends tmux what VTE sends for a click, `ESC [ < 64 ; col ;
  row M` up and 65 down (SGR, 1006, which tmux asks for), with `feed_child`. Horda would have to
  know where the pointer is in cells, and that tmux asked for the mouse at all: while the banner
  shows a lost connection, nobody did. Fiddly, and thrown away with the next VTE.
- `Q_terminal_wait`: wait for Fedora's VTE, or the workaround now?
- A test either way: `Desktop.scroll` over a terminal tab, counting what tmux gets, or how far its
  copy mode went.

## The code tab's script, once WebKit is fixed

WebKit main still gives the touchpad's pixels as wheel ticks (`handleScroll` in
`WebKitWebViewBase.cpp`). Once it doesn't, `TOUCHPAD` changes nothing and can go, but nothing
tells: the test passes either way.

- `Q_webkit_bug`: report it at bugs.webkit.org, with R_touchpad_scrolling's numbers? Then the bug
  says when.

## On graduation

R_touchpad_scrolling gets the first VTE release with the fix, as Fedora ships it, and the line
about WebKit main once that changes.
