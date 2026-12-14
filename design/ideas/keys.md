# Horda's keys, re-thought

Alt+1 to Alt+9 for the folders and the terminals, the tabs one goes between all day, and a key of
its own for Projects. Horda takes Alt+1 to Alt+9 already, from code-server's editors and from bash's
count (`R_code_server_keys`, `R_terminal_keys`), so counting from the first tab after Projects takes
nothing new from the tabs. In the code, `_switch` in `horda/ui/window.py` would add one to the place.

Every key below was checked in code-server, bash, fish and Claude Code, as Horda's keys reach none of
them, and against GNOME, which keeps its own from every window (`R_gnome_keys`).

## `Q_projects_key`: which key shows Projects

| Key | code-server | bash | fish | Claude Code | |
|---|---|---|---|---|---|
| **Alt+0** | the last editor of the group | a count | — | — | Leaning to it: one more of the family Horda takes anyway, by the key's place as Alt+1 is, and Projects is the tab before 1. But in GNOME Console and `Adw.TabView` Alt+0 is the tenth tab. |
| Alt+P | Find: keep the case | search the history back | add a pager | **the model picker** | No: it is the agent's own key, and fish's and bash's. |
| Alt+Home | a list's first item | — | — | — | Browsers' key for the home page. Needs Fn on many laptops; could be a second key beside Alt+0. |
| Alt+Q, Alt+J, Alt+A, Alt+I, Alt+M | — | — | — | — | Free everywhere, and none of them means Projects. |

## Holes: what no tab and no GNOME takes

- **Alt+A, Alt+I, Alt+J, Alt+M, Alt+Q,** and Alt+K, which code-server takes only in its
  keyboard-shortcuts editor. Six or seven keys, no more: a **leader key** (terminal-tabs.md) is the
  way to more of them.
- **Shift+Alt+Page Up, Page Down, Home and End.**
- Ctrl+Shift+Q and Ctrl+Shift+W, which code-server leaves. *Untested* what a terminal tab loses with
  them; Ctrl+Shift+U, the third, is probably the input method's Unicode entry.
- Not holes, though code-server leaves them: Shift+Alt with a letter (bash reads it as Alt with the
  letter), Alt+B, D, O, U, X and Y (bash, fish or Claude Code), Ctrl+Alt with a letter (bash takes
  several, GNOME takes T).

## What the keys of today cost

- `Q_terminal_key`: **Alt+T**, a terminal, takes Claude Code's extended thinking, bash's and fish's
  transpose words, and code-server's Terminal menu. Ctrl+Shift+T is code-server's "reopen closed
  editor", Ctrl+Alt+T is GNOME's terminal on Ubuntu. Keep it, as the meaning is worth the loss? Or
  Ctrl+Shift+Alt+T, which code-server and GNOME leave, *untested* in a terminal.
- `Q_move_tab_keys`: **Shift+Alt+Left and Right**, moving a tab, take code-server's shrink and expand
  selection, in every editor. Shift+Alt+Page Up and Page Down are free everywhere. Ctrl+Shift+Page Up
  and Down, which browsers move a tab with, stay code-server's: it moves an editor with them.
- `Q_switch_keys`: **Alt+Left and Right**, the tab before or after, take bash's word back and on
  (Ctrl+Left and Right still do it), fish's token back and on and its folder history, the same in
  code-server's own terminal, and Alt+Right of its Quick Open, which opens in the background. Ctrl+Page
  Up and Down, the browsers' keys, are code-server's next and previous editor.
- **Ctrl+0**, zoom back to 100 %, takes code-server's "focus the side bar". Ctrl+= and Ctrl+- take
  nothing.
- **Alt+1 to Alt+9** take code-server's editors by place and bash's count. Worth it.
