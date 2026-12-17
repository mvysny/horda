# Tab groups: a project's tabs together

Today the tabs stand in the order they were opened, or as they were dragged, and Alt+1 to Alt+9
count them by place (`D_keys`). A project's code-server, lazygit and terminals end up apart, so the
user drags them together by hand; and every tab opened or closed before one changes its digit.

Instead: the tabs grouped by project, in an order Horda keeps, and the digits on the groups. The
owner's call, 2026-12-17; each point below was agreed then, unless it is a `Q_`.

## The bar

```
Horda  0:≡   web ▸sudo dnf upgrade   1: shop IDE ⑂ ▸✳ Claude Code ▸~/w/shop   2: shop › faster-terminal IDE ▸⠹ Claude Code   3: api IDE ▸✳ Claude Code🔔
```

- **A group is a label, then its tabs.** The label is no tab: it has no page to show, no `×`, and
  a click on it does what its Alt and digit do.
- **In a group: the IDE first, if open, then lazygit, then the terminals in the order they
  opened.** No tab moves by hand: dragging a tab, Shift+Alt with the page keys, the preferences'
  switch that moves tabs with Shift+Alt and the arrows, and its `arrows_move_tabs` in the state
  file all go.
- **Groups by their digit,** so the bar's order is the digits' order; the groups past the ninth,
  which have none, after them.
- **A VM's own group first,** before every project: its terminals in the home folder
  (`D_vm_upkeep`) and in folders from the root, such as `/etc`. Labelled with the VM's name, and
  never given a digit. One such group per VM that has any.
- **One line per tab,** as the tabs were before the subtitles came:
  - code-server's reads `IDE`;
  - lazygit's is its icon alone;
  - a terminal's is its icon and the title its program set: `✳ Claude Code` for an agent, and the
    shell's folder for fish, which sets it as its title. Its folder's name while nothing set one.
  - A terminal's title is as wide whatever it says, as the subtitle is today (`D_title_bar`), so
    that a program changing it many times a second moves no tab.
  - The folder's name moves from every tab onto the group's label, and the VM's colour still tints
    each tab.
- **A group wraps whole:** it is one item of the flow, so the bar breaks between groups; only a
  group wider than a row breaks inside.

## Which group a tab is in

- **A group is a folder in a VM,** keyed by the VM's UUID and the folder: `shop` in `web` and
  `shop` in `phone` are two groups, each in its VM's colour.
- **A tab stays in the group it was opened in.** Alt+T from any tab of `shop` opens a terminal in
  `shop`'s group, also when the shell it follows is in another project by then; a `cd` later moves
  nothing.
- **From Projects:** a folder's row opens in that folder's group, a VM's row in the VM's group.
- **A worktree is a group of its own.** code-server opens it as a window of its own, which is a
  tab of its own (`D_links`); as its own group it keeps "the IDE first". When its folder is inside
  a project that the VM lists (`D_projects`), as Claude Code's `.claude/worktrees/x` is, the
  label is `shop › x`, the project's part paler. It takes a digit as any group does.

## Keys

- **Alt+N shows group N's first tab:** its IDE, or the first tab it has. Pressed again while in
  group N, the next tab of the group, and from the last back to the first, as Windows' Win and a
  digit go through one app's windows. The first tab and not the one last seen, for keys that
  always do the same; to be looked at again once it has been used.
- **The digits stay with the groups.** A new group takes the lowest digit that is free, and keeps
  it while it is open; closing a group renumbers no other.
- **Pinned to a digit, a project keeps it** after its group closes and after a restart: Alt+N then
  opens its IDE if it has no group, so the key that goes to a project also starts it. Pinned from
  Recent in Projects; see `Q_pinning`.
- **Alt+I shows the group's IDE,** opening it if the group has none. Today it does that from a
  terminal only.
- **Shift+Alt with the page keys goes to the group before or after,** as moving the tab no longer
  needs them. Alt with them still goes tab by tab, across the groups. With the arrows: `Q_arrows`.
- Alt+0 and Alt+Home show Projects, as today.

## The mockup, 2026-12-17

Drawn offscreen from Horda's own pieces: the real `TitleBar` for today's bar, and for the groups
the tabs' style sheet, `_Flow` and the VMs' palette. Nine tabs in three projects, one of them a
worktree, and a VM's own terminal, at 1920 pixels and at 1000.

- The groups read at a glance, and in the narrow window each wrapped row starts with a group.
- **Not narrower than today:** in one row, today's tabs took 1548 pixels, the groups 1706 (A) and
  1682 (B). The labels take more than the shorter titles give back; the worktree's
  `shop › faster-terminal` takes most. See `Q_width`.

## Open questions

- `Q_label_look`: A, the label and a gap before it; or B, the label and its tabs on a band of the
  text's colour, faint. B tells the groups apart better when they wrap; A is quieter.
- `Q_width`: where the width comes back from, if it has to.
  - A terminal's title at 120 pixels rather than 140: `✳ Claude Code` takes about 107;
    `~/w/shop` leaves half of 140 empty anyway.
  - The `×` shown only on the shown tab and under the pointer, as Firefox does: 30 pixels a tab.
  - A worktree's label as `x` alone, with a worktree's icon instead of `shop ›`.
- `Q_pinning`: how a digit is pinned and shown.
  - Alt+A's menu on a group's tab or on a row of Recent: "Pin to Alt+3", "Unpin". Recent shows
    the digit on a pinned row, and a pinned row stays in Recent, however long ago it was opened.
  - Pinned digits are kept for their projects: a new group skips them. Pinning a digit that an open
    group has gives that group the lowest free one.
  - A pinned project whose group is closed: nothing in the bar, as Projects shows it, rather than
    a label without tabs, as a pinned app is on Windows' taskbar.
- `Q_restored_group`: after a restart, a terminal comes back from its tmux session, which knows
  where it started but not where it was opened. Where it started gives the same group, but for a
  terminal opened from a shell that had gone to another project: that one would come back in the
  other project's group. Either live with it, or keep the group in the session, as a tmux option
  that Horda sets; read back from the VM, it would be untrusted, used only to find a group and shown
  as plain text.
- `Q_vm_label`: `web` alone may read as a project of that name; `~ web` or a computer's icon
  before it would say it is the VM's own group.
- `Q_arrows`: where the preferences give Alt and the arrows to the tabs, Shift+Alt and the arrows
  could go between the groups, as the page keys do; but they are code-server's shrinking and
  expanding of the selection, which the owner kept off moving tabs unless a switch said so
  (`D_keys`). Proposed: they stay code-server's, and the switch goes rather than being kept for
  the groups.
- `Q_close_group`: a "Close Project" in Alt+A's menu, closing all of a group's tabs, each
  terminal asking first as its `×` does.

## On graduation

- `D_keys`: the digits by group rather than by place, reversing the owner's call of 2026-12-16;
  Alt+N pressed again; Shift+Alt with the page keys between groups; the switch that moved tabs
  gone.
- `D_title_bar`: the groups and their labels, one line per tab, and the drag gone.
- The module map's "which keys go between the tabs" (`horda/tab_keys.py`) loses moving them.
