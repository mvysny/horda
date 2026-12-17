# Tab groups: a project's tabs together

Today the tabs stand in the order they were opened, or as they were dragged, and Alt+1 to Alt+9
count them by place (`D_keys`). A project's code-server, lazygit and terminals end up apart, so the
user drags them together by hand; and every tab opened or closed before one changes its digit.

Instead: the tabs grouped by project, in an order Horda keeps, and the digits on the groups. The
owner's calls, 2026-12-17; each point below was agreed then, unless it is a `Q_`.

## The bar

```
Horda  0:≡  (🖥 web ▸sudo dnf upgrade)  (1: shop IDE ⑂ ▸✳ Claude Code ▸~/w/shop)  (shop/faster-terminal IDE ▸⠹ Claude Code)  (3: api IDE ▸✳ Claude Code🔔)
```

- **A group is a label and its tabs, on a band of its own:** the text's colour, faint, with
  rounded ends, as in the second mockup. The label is no tab: it has no page to show, no `×`, and
  a click on it does what its Alt and digit do.
- **The label:** the digit, paler, as `1:`, then the folder's name in semibold.
- **A folder inside a project, such as a worktree, has its label on two lines:** the project's name
  on top, in semibold, and the folder's own name under it, smaller and paler, as a terminal's title
  is today (`D_title_bar`), cut at about 120 pixels. Inside a project is by its path, among the
  projects that the VM lists (`D_projects`); Claude Code's `.claude/worktrees/x` is inside its
  project's folder. Where its group goes and whether it has a digit: `Q_sub_digit`.
- **In a group: the IDE first, if open, then lazygit, then the terminals in the order they
  opened.** No tab moves by hand: dragging a tab, Shift+Alt with the page keys or the arrows, the
  preferences' switch that moved tabs with Shift+Alt and the arrows, and its `arrows_move_tabs` in
  the state file all go. Should moving be missed, it comes back as a change of its own.
- **Groups by their digit,** so the bar's order is the digits' order, gaps and all; the groups
  without one after them.
- **A VM's own group first,** before every project: its terminals in the home folder
  (`D_vm_upkeep`) and in folders from the root, such as `/etc`. Labelled with the VM's name, and
  never given a digit. One such group per VM that has any. Its label: `Q_vm_label`.
- **One line per tab,** as the tabs were before the subtitles came:
  - code-server's reads `IDE`;
  - lazygit's is its icon alone;
  - a terminal's is its icon and the title its program set: `✳ Claude Code` for an agent, and the
    shell's folder for fish, which sets it as its title; its folder's name while nothing set one.
  - A terminal's title is 120 pixels wide whatever it says, as the subtitle is as wide today, so
    that a program changing it many times a second moves no tab. `✳ Claude Code` takes about 107.
  - Every tab keeps its `×`: one shown only under the pointer would either move the tabs after it
    or cover the end of the title.
  - The folder's name moves from every tab onto the group's label, and the VM's colour still tints
    each tab.
- **A group wraps whole:** it is one item of the flow, so the bar breaks between groups; only a
  group wider than a row breaks inside.
- **Symbolic icons in the text's colour:** the tabs' `×`, a terminal's icon and Projects', as the
  bell and lazygit's already were; Qt drew Adwaita's own dark grey, which a dark style hid. Done
  on this branch, ahead of the rest.

## Which group a tab is in

- **A group is a folder in a VM,** keyed by the VM's UUID and the folder: `shop` in `web` and
  `shop` in `phone` are two groups, each in its VM's colour.
- **A tab stays in the group it was opened in.** Alt+T from any tab of `shop` opens a terminal in
  `shop`'s group, also when the shell it follows is in another project by then; a `cd` later moves
  nothing. After a restart: `Q_restored_group`.
- **From Projects:** a folder's row opens in that folder's group, a VM's row in the VM's group.
- **A worktree is a group of its own.** code-server opens it as a window of its own, which is a
  tab of its own (`D_links`); as its own group it keeps "the IDE first".

## Digits

- **A folder gets its digit when it goes into Recent,** which is when it is opened: the lowest
  digit that no folder in Recent has. None if all nine are taken; it tries again the next time it
  is opened.
- **The digit is kept beside its folder in Recent,** in the state file, so it stays after the group
  closes and after a restart; Recent shows it on the folder's row.
- **It is given back when the folder leaves Recent:** forgotten there, or pushed out by the newer
  ones, past the 20 that Recent keeps.
- **Alt+N shows group N's first tab:** its IDE, or the first tab it has. With no group open, the
  folder opens, as from its row. Pressed again while in group N, the next tab of the group, and
  from the last back to the first, as Windows' Win and a digit go through one app's windows. The
  first tab and not the one last seen, for keys that always do the same; to be looked at again
  once it has been used.

## Other keys

- **Alt+I shows the group's IDE,** opening it if the group has none. Today it does that from a
  terminal only.
- **Shift+Alt with the page keys goes to the group before or after.** Alt with them still goes tab
  by tab, across the groups. Shift+Alt with the arrows does nothing of Horda's: it stays
  code-server's shrinking and expanding of the selection.
- **"Close Project" in Alt+A's menu** closes every tab of the group, each terminal asking first as
  its `×` does.
- Alt+0 and Alt+Home show Projects, as today.

## The mockups, 2026-12-17

Drawn offscreen from Horda's own pieces (`design/testing.md`): the real `TitleBar` for today's
bar, and for the groups the tabs' style sheet, `_Flow` and the VMs' palette. Nine tabs in three
projects, one of them a worktree, and a VM's own terminal, at 1920 pixels and at 1000.

- The first had two looks, A, a label and a gap before each group, and B, each group on a band;
  the owner chose B. Its worktree's label was one line, `shop › faster-terminal`, and its terminal
  titles 140 pixels wide: the groups took 1682 pixels in one row where today's tabs take 1548.
- The second, with the worktree's label on two lines and the titles at 120 pixels: 1541 pixels,
  today's 1551. The labels cost no width any more.
- In the narrow window each wrapped row starts with a group, and a worktree's long name is cut
  under its project's.

## Open questions

- `Q_sub_digit`: a folder inside a project, such as a worktree, takes a digit by the rule above,
  and a worktree is often opened once and gone the next day: a few of Claude Code's and the nine
  digits are taken. Proposed, and drawn so in the second mockup: no digit of its own, never
  pinned, and its group right after its project's, or where its project's would stand by its
  digit; reached with Shift+Alt and the page keys, or a click.
- `Q_restored_group`: after a restart, a terminal comes back from its tmux session, which knows
  where it started but not where it was opened. No IDE comes back to match it against (see
  `terminal-tabs.md`), and the VM's list of projects may come after its sessions, so going by
  where it started would land a terminal started in `shop/src` in a group of its own, or move it
  once the list comes. Proposed: the group kept in the session, as a tmux option that `create`
  sets as the folder is set now, in base64, and that the sessions' listing reads back; read from
  the VM, it is untrusted, used only to find a group and shown as plain text. A session without
  one, from an older Horda or made by hand, goes to the group of the folder it started in.
- `Q_vm_label`: proposed, and drawn in the second mockup: Adwaita's computer icon before the VM's
  name, so that `web` doesn't read as a project of that name.
- `Q_pin_by_hand`: no way yet to give a folder a digit of the user's choosing, or to take one
  away but by forgetting the folder. Left until missed.

## On graduation

- `D_keys`: the digits by group rather than by place, reversing the owner's call of 2026-12-16,
  and given to the folders in Recent; Alt+N pressed again; Shift+Alt with the page keys between
  groups; moving tabs and its switch gone.
- `D_title_bar`: the groups on their bands and their labels, one line per tab, and the drag gone.
- The module map's "which keys go between the tabs" (`horda/tab_keys.py`) loses moving them.
