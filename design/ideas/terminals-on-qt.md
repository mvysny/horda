# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget
(D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662, the last commit
before the move.

What is left is the owner's to try on the laptop, as the tests have no such hardware or setup;
delete what works, and this file with the last:

- An input method that composes whole words, such as IBus's for Japanese. Dead keys work.
- A display scaled up, such as to 150 %: sharp text, no gaps between the lines or cells.

A bug, seen by the owner on 2026-12-25 at a zoom of 120 %: thin lines run through what is built of
block characters (U+2580 to U+259F), such as Claude Code's mascot. qtermwidget paints them as the
font's glyphs, which don't fill their cells; coloured backgrounds are solid. Measured offscreen,
qtermwidget 2.5.0, with 5 fonts of Fedora's, at scales of 100 % and 150 %:

- qtermwidget rounds a cell's width to whole pixels. Where it rounds up, as at 10 and 12 points, the
  glyph is narrower than its cell, and each cell has a line beside it, whatever the font or its
  hinting. At 13 points the cell is as wide as at 12, 10 pixels, and there is no line. So Horda could
  give it the next bigger size whose glyph fills the cell. It has no switch for block characters:
  `setDrawLineChars` is for frames, which it draws itself.
- Lines between the rows depend on the font: Noto Sans Mono, Fedora's `Monospace`, always has them,
  Source Code Pro never.
