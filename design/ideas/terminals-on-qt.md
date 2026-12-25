# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget or by Horda's
own, with pyte (D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662,
the last commit before the move.

What is left is the owner's to try on the laptop, as the tests have no such hardware or setup. Each
in both drawings, which a switch in the preferences changes; delete what works, and this file with
the last:

- An input method that composes whole words, such as IBus's for Japanese. Dead keys work in both.
- A display scaled up, such as to 150 %: sharp text, no gaps between the lines or cells.

A bug, put off by the owner on 2026-12-25: `TerminalView` doesn't show what is being composed, the ´
before its e, where qtermwidget draws it at the cursor. Its `inputMethodEvent` takes the
`commitString` alone and drops the `preeditString`. With a dead key that is a missing hint; an input
method's word would be typed unseen.

A bug, put off by the owner on 2026-12-25: in `TerminalView`, thin lines run through what is built of
block characters (U+2580 to U+259F), such as Claude Code's mascot, at nearly every zoom, and frames
break between the rows with Noto Sans Mono, Fedora's `Monospace`. It paints both as the font's
glyphs, which don't fill their cells, whose width has a fraction of a pixel; it could paint both
itself, as rectangles. qtermwidget had the lines beside its cells too, until Horda made the font fit
them (`qterm_view.fitted`); the lines between its rows stay with such a font, and not with others,
such as Source Code Pro.
