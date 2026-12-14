# A touchpad scrolls the tabs far too fast

Two fingers on a touchpad scrolled Horda's tabs many times as far as Thunderbird or Alacritty do.
GTK 4 gives a touchpad's scroll in pixels, and VTE and WebKitGTK both take each pixel for a click
of the wheel; see R_touchpad_scrolling for the numbers.

Both are set right in Horda now, each a workaround with an end:

- the code tabs by `code_tab.TOUCHPAD`, which rewrites a touchpad's `wheelDeltaY`, which VS Code
  reads, and leaves the wheel's alone;
- the terminals, on a VTE older than its fix, by `terminal_tab._scroll_by_clicks`, which makes GTK
  hand VTE one click for every 10 px.

What is left:

## The VTE with the fix

VTE has it (vte#2720) on its 0.84 branch and master since 2026-12-05. `_vte_scales_touchpad`
guesses that 0.84.4 and 0.85.1 are the first releases with it, as the next ones from those
branches.

- Once one is out, check that guess against its NEWS, and then, on it, that 20 px over a terminal
  send tmux about one wheel event, with `Desktop.scroll`.
  `test_a_touchpad_scrolls_back_about_as_far_as_the_fingers_moved` passes with either.
- `_scroll_by_clicks` stays as long as a distro Horda runs on ships an older VTE: Ubuntu 26.04 has
  0.84.0, Fedora 45 0.84.1.

## The code tab's script, once WebKit is fixed

WebKit main still gives the touchpad's pixels as wheel ticks (`handleScroll` in
`WebKitWebViewBase.cpp`). Once it doesn't, `TOUCHPAD` changes nothing and can go, but nothing
tells: the test passes either way.

- `Q_webkit_bug`: report it at bugs.webkit.org, with R_touchpad_scrolling's numbers? Then the bug
  says when.

## On graduation

R_touchpad_scrolling gets the first VTE release with the fix, and the line about WebKit main once
that changes; the workarounds go, with their tests' comments.
