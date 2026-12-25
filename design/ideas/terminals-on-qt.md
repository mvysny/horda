# The terminals on Qt: what is left

The terminals came back after the move to Qt (D_qt_webengine), drawn by qtermwidget
(D_qtermwidget). GTK's Horda, its terminals and their preferences, is at c713662, the last commit
before the move.

What is left is the owner's to try on the laptop, as the tests have no such hardware; delete this
file with it:

- A display scaled up, such as to 150 %: sharp text, no gaps between the lines or cells.

Known: with some fonts, Noto Sans Mono, Fedora's `Monospace`, among them, thin lines stay between
the rows of what is built of block characters, such as Claude Code's mascot; not with others, such as
Source Code Pro. Those beside its cells went, as Horda makes the font fit them
(`qterm_view.fitted`).
