# Shift+click opens nothing in qtermwidget's terminal

In a terminal that qtermwidget draws, the default, a Shift+click on a web address opens nothing, at
least on the tests' mutter. qtermwidget hands the address to `urlActivated` on the press, Shift
held or not, and `QTermView._link` follows it only with Shift held, which it asks
`queryKeyboardModifiers()`: on Wayland that said `NoModifier` while Shift was held
(R_headless_keys). No test Shift+clicks in qtermwidget's terminal; the one that does is
TerminalView's, whose press reads Shift from the event.

## The fix

- `QTermView.eventFilter` sees the left button's press before qtermwidget does, which activates the
  link while it handles that press: keep the press's own keys there, and let `_link` read them.
- Open on the release, at the same address, as TerminalView does and D_terminal_links says, rather
  than on the press: a press may become a drag. `getHotSpotAt` says which hot spot is under the
  pointer at the release (R_qtermwidget); a qtermwidget without it opens on the press, as now.
- A test, as `test_shift_click_opens_a_link_in_the_normal_browser`, in qtermwidget's terminal.

- `Q_hover_shift`: TerminalView's `_drawn` asks `queryKeyboardModifiers()` too, for the underline
  under the pointer while Shift is held; on Wayland it would drop it at every change of the screen.
  Leave it to the links' rework, which changes the hover anyway.

## On graduation

D_terminal_links: a click opens on the release, in both terminals. The doc comments of
`QTermView._link` and `eventFilter` say where the keys come from and why.
