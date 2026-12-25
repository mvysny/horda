# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget or by Horda's
own, with pyte (D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662,
the last commit before the move.

What is left is the owner's to try on the laptop, as the tests have no such hardware or setup. Each
in both drawings, which a switch in the preferences changes; delete what works, and this file with
the last:

- A long Claude Code chat: it scrolls back and draws nothing wrong.
- An input method that composes whole words, such as IBus's for Japanese. Dead keys work in both.
- A display scaled up, such as to 150 %: sharp text, no gaps between the lines or cells.
- The preferences' Terminal tab with a font whose family the list doesn't have, as GNOME's
  `Monospace`.

A bug, put off by the owner on 2026-12-25: `TerminalView` doesn't show what is being composed, the ´
before its e, where qtermwidget draws it at the cursor. Its `inputMethodEvent` takes the
`commitString` alone and drops the `preeditString`. With a dead key that is a missing hint; an input
method's word would be typed unseen.
