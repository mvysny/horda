# Links that programs set (OSC 8), opened on a second click

Claude Code shows a markdown link as its words alone, `PR #11`, with the address behind them as
OSC 8 (R_claude_code_links). In Horda that opens nothing: tmux passes OSC 8 on only to a terminal it
gives the `hyperlinks` feature, Horda's get none (R_tmux), and Horda turns qtermwidget's links off
besides (D_terminal_links: the text could say one address and the click open another).

## The design, the owner's

A click on such a link, with Shift or without, opens nothing yet: a popup spells the address out,
and a second click, on the popup, opens it. What opens is what the user read, in the popup.

- The second click goes on the popup, not on the link: a double click on a word would otherwise
  open what nobody read. The popup sits below the pointer, not under it, and takes no click within
  the double-click time of its showing.
- The popup is plain text, never markup (`rows.tooltip`), with the host set apart.
- **Anything funny in the address and nothing opens:** the popup says what is funny, such as "This
  link has bidi or control characters: Horda won't show it or open it", and spells nothing out.
  Funny is:
  - a scheme other than `http` and `https` (D_links);
  - a control character, C0, C1 or DEL; a bidi control or any other format character, Unicode's
    `Cf` (U+200B to U+200F, U+202A to U+202E, U+2066 to U+2069, U+FEFF…); a space or a line or
    paragraph separator; a private-use, unassigned or surrogate code point;
  - a user name in the address, `https://github.com@evil.example/`;
  - a host that isn't ASCII, which could be a look-alike of another.
- An address at the VM's `localhost` opens at a port forwarded to it, as a Shift+click's does.
- A plain click acts on the release, as Shift+click does: the press still goes to tmux, so a drag
  from a link still selects.
- A Shift+click on a link whose address is the very address its text shows opens at once, as a
  Shift+click on an address does today.
- Escape, a click elsewhere or another tab closes the popup.

## Telling tmux, the owner's

Horda says it has the links, `tmux -T hyperlinks attach-session …`, and they work if the VM's tmux
takes it. The feature is that client's alone: no server option changes, so the user's own terminals
on that tmux stay as they are. A tmux before 3.2 refuses `-T` and wouldn't attach at all, so the
attach says it only after `tmux -T hyperlinks -V` ended with 0 (R_tmux). With it, tmux 3.8 passes
the links on to qtermwidget; without it, none (R_tmux).

- `Q_qtermwidget_230`: does Ubuntu's qtermwidget 2.3.0, which has no OSC 8, drop one cleanly?
  pyte does (R_pyte). A test that feeds one, run by CI on Ubuntu 26.04, says.

## In each terminal

- **qtermwidget 2.5.0:** turn its links on. A click on a link hands its address to `urlActivated`
  as a click on an address does, and the signal can't tell them apart, but `getHotSpotAt` and the
  hot spot's type info can, through ctypes (R_qtermwidget). It activates on the press, with no key
  held; Horda keeps the address and the hot spot, and acts on the release, on the same hot spot.
  It also underlines a link under the pointer with no key held, and a hot spot reaches a column
  past its text (R_qtermwidget): both can stay.
- **pyte** drops OSC 8 (R_pyte). Horda's screen of it keeps the link that is open and notes it on
  every cell drawn, as Horda already reads SU, SD and `bce` that pyte misreads.
- **qtermwidget 2.3.0** has no links: its terminals show the text alone.

## A bug the trial found

In qtermwidget's terminal a Shift+click on an address opens nothing, at least on the tests' mutter:
`QTermView._link` asks `queryKeyboardModifiers()`, which says no Shift there (R_headless_keys). The
press that qtermwidget activates the link on reaches `QTermView.eventFilter` first, with its keys:
take them from there. No test Shift+clicks in qtermwidget's terminal; one should.

## On graduation

D_terminal_links says why links that programs set open on a second click, and what is funny;
D_qtermwidget and D_terminal_escapes lose "the links that programs set are off"; R_qtermwidget's
line "Links that programs set (OSC 8) are on until turned off" says what Horda does with them.
