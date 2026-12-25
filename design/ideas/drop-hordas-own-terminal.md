# qtermwidget draws every terminal, and Horda's own goes

Two widgets draw a terminal: qtermwidget's `QTermView`, the default, and Horda's own
`TerminalView`, which paints pyte's screen in Python. Drop the second, with pyte.

`D_qtermwidget` keeps it for when qtermwidget isn't installed, doesn't load, or draws something
wrong. Horda is now a Flatpak that brings qtermwidget 2.5.0, pinned by its commit, so the first two
happen only in a checkout, where an error in the tab says more than a slower terminal does.

## Decided (owner, 2026-12-25)

- **qtermwidget alone,** if it passes the owner's tries on the laptop. What is left of them is in
  `terminals-on-qt.md`: an input method that composes whole words, and a display at 150 %. Only
  qtermwidget has to pass, not both drawings as that file says. If one fails, Horda's own stays
  until it is fixed.
- **Horda is developed on Fedora from now on,** so what Ubuntu 26.04's qtermwidget 2.3.0 lacks, the
  links that programs set and the cursor's colour, holds nothing up.

## What it gives

- About 1,200 lines fewer: `horda/ui/terminal_view.py`, 739, and pyte's part of
  `horda/terminal.py`, about 465. pyte and wcwidth leave the Flatpak.
- Links, paths, the rectangle's copy and the pointer are written once, not twice.
- The tests run what users run: `open_window` in `tests/conftest.py` opens Horda's own unless told
  otherwise, so most of `test_terminal_tab.py` never sees the default terminal.
- The bug in `terminals-on-qt.md`, that `TerminalView` doesn't show what is being composed, goes
  with it.

## What it costs

- **The terminal that parses a VM's bytes in Python alone.** A memory bug in qtermwidget's parser
  runs code in Horda's process. The switch helps only who turns it off, and Chromium's network
  service runs in that process as well. The Flatpak keeps such code from the user's files but
  `~/Downloads`; it doesn't keep it from Horda's key, and so from the other VMs. `D_qtermwidget`
  has to say this.
- **A theme's colours for selected text,** which 39 of the 180 themes set, Catppuccin Latte, the
  default, among them. qtermwidget swaps the cell's own two colours instead, as it does today.
- **The tests' move to qtermwidget.** Pixels tell the colours, as two tests do already: the
  background's in a corner, the cursor's on its line. The edges of letters are blended, so a test of
  the text's colour would print `█`.

## Steps

On a branch, the tests first:

1. `open_window` opens qtermwidget's terminal by default. What fails says how much depends on
   Horda's own; nothing is deleted yet.
2. The preferences' preview, `_Sample`, becomes a `QTermView` that runs no program. It has `feed`
   too; not tried.
3. Out go `TerminalView`; `Terminal`, `_Filter`, `_Stream`, `_Screen` and their like in
   `horda/terminal.py`; the tests of pyte's screen in `test_terminal.py`; `in_both_drawings`; the
   protocol `TerminalWidget`, which has one widget left. `Program`, the pty and the readers of the
   bytes stay: `QTermView` stands on them.
4. Out goes the switch: `horda/terminal_drawing.py`, its line in the preferences, and
   `terminals_use_qtermwidget` in the state, which ignores a name it doesn't know, so an older
   file still opens.
5. If qtermwidget doesn't load, the terminal's tab says why, in place of the toast and the fallback.
6. pyte goes from the Flatpak's manifest, `pyproject.toml`, `ci.yml`, `DEVELOPING.md`, `README.md`
   and `AGENTS.md`, and wcwidth from the manifest.
7. `D_qtermwidget` is rewritten and `R_pyte` goes, with what cites it; the comments that explain
   `QTermView` by "as in TerminalView" say it themselves.

## Open

- `Q_ubuntu`: does Ubuntu go as a place to develop Horda: its CI job, `tests/in-container ubuntu`,
  its part of `DEVELOPING.md` and what the code does for qtermwidget 2.3.0? A change of its own,
  after this one, and not before a job runs the Flatpak's own Qt, as `ci-on-the-flatpak.md` has it:
  until then Ubuntu's job is the only one with a Qt older than Fedora's. Ubuntu in the VMs and on
  the boxes stays, and so does the Flatpak there.
