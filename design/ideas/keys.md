# Horda's keys, re-thought

Every key below was checked in code-server, bash, fish, Claude Code and nano, as Horda's keys
reach none of them, and against GNOME, which keeps its own from every window (`R_code_server_keys`,
`R_terminal_keys`, `R_gnome_keys`). In bash and nano a key Horda takes can still be typed as Esc and
then the key; in fish and Claude Code it can't.

## Decided

| Keys | What they do | What they take |
|---|---|---|
| Alt+1 to Alt+9 | the first to the ninth tab after Projects | code-server's editors by place, bash's count; as today |
| Alt+0, Alt+Home | Projects | code-server's last editor and a list's first item; bash's count; nano's end of paragraph and top of the screen |
| Alt+Page Up, Alt+Page Down | the tab before or after | code-server's scrolling by a page without moving the cursor; nano's anchors |
| Shift+Alt+Page Up, Shift+Alt+Page Down | move the tab one place | nothing anywhere |
| Alt+T | a terminal, as today | Claude Code's extended thinking, bash's and fish's transpose words, nano's cut to the end, code-server's Terminal menu: all rare, and Horda's terminal stands in for code-server's |

Shift+Alt+Left and Right go back to code-server, which shrinks and expands the selection with them.
They read as code-server's Ctrl+Page Up and Down, its editor before or after, one level up.

## Open

- `Q_switch_keys`: drop Alt+Left and Right? Alt+Page Up and Down do it now, and they take bash's word
  back and on, fish's token back and on and its folder history, the same in code-server's own
  terminal, and Alt+Right of its Quick Open, which opens in the background.
- `Q_code_key`: a key that shows the folder's code-server again, after its tab was closed: from a
  terminal, the folder it started in, the one in its title? **Alt+C** takes code-server's Find:
  match case, bash's and fish's capitalize, nano's cursor position, and fzf's Alt+C, which changes
  into a folder fzf picks and which Horda's own search copies. **Alt+I**, for IDE, takes only nano's
  auto indent.
- `Q_close_key`: **Alt+W** closes the tab. It takes code-server's Find: whole word, fish's whatis,
  and nano's find next, a key nano users press often. A slip from Ctrl+W, code-server's close of an
  editor, closes the whole tab; a terminal's tab ends its tmux session, and asks first only if
  something other than the shell runs. Ask always, for a terminal?
- A **leader key** isn't needed for these three. If one is, later: Alt+A is free in all but nano,
  where it sets the mark.

Free everywhere but nano, for whatever comes: Alt+A, Alt+I, Alt+J, Alt+M, Alt+Q, and Alt+K, which
code-server takes only in its keyboard-shortcuts editor.
