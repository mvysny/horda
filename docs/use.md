---
title: Using Horda
nav_order: 5
---

# Using Horda

## Projects and Hosts

Projects and Hosts are the two parts of the first tab, side by side; where the tabs leave them less
than about 1100 pixels, Hosts is below Projects. Projects has the search, and the matches show there; Hosts has
the hosts and their VMs.

### Find a folder

Type to find a folder in any running VM. It matches the way fzf's Alt+C does: `wshop` finds
`work/shop`, also through a link to a folder. The recent folders that match come first, under
Recent, those in a running VM before those in one that is off. The other matches follow, projects
first: folders with `.git` or a build tool's file, such as `pom.xml`, `build.gradle` or
`pyproject.toml`. The folders inside a project are left out, and so are hidden folders,
`node_modules` and `~/snap`, where Ubuntu's snaps keep their data. Click a match to open it, or use
the [keys](keys.md).

### Recent folders

Recent has the last 20 folders you opened, under the search, newest first. A folder in a VM that is
off opens all the same: its tab starts the VM, says that it boots, and shows code-server, or the
terminal, once the VM answers. A folder that is gone, or whose VM or host is, is left out. Its `×`,
or Delete, takes a folder off the list at once; it is back the next time you open it.

### What a project opens with

A project opens with its IDE, or a terminal or Claude Code alone if the preferences say so, for when
you want to chat right away, or an IDE that starts compiling is in the way. A worktree opens with
the same. A project that has tabs already shows its first one.

## VMs

- **A VM's state** is the icon in front of it: a green ▶ while it runs, a grey ■ while it is off,
  and its name dimmed, a grey ⏸ while it is paused or shutting down.
- **Start** a VM with the Start in its row. Its folders can be found as soon as it answers.
- **A terminal in a VM's home folder,** for looking after the VM, such as updating it: Terminal in
  its row, which also starts a VM that is off: the terminal says that it boots, and is there once
  the VM answers. It opens in the VM's own group, after the projects.
- **Shut a VM down** with Shut down: its system is asked to shut down, as by its power button,
  and a spinner turns until the VM is off. A VM that ignores the request goes on
  running; Shut down asks again.
- **A colour** per VM is the block that each group of its tabs is on, and the group whose tab is
  shown has its block a little deeper in it, so a glance says in which VM a tab is and which
  project is shown. In Projects, each folder names its VM on a pill of that colour. A new
  VM gets the colour that the fewest others have; the dot in front of its name changes it or takes
  it away.

## Tabs

The tabs are at the left side of the window, one under the other, in groups: a folder's, its label
first, such as `shop`; then its code-server, `IDE`, and its terminals, each with the title its
program set, such as `✳ Claude Code`. The icon in front says what a tab is: lazygit's is a branch,
and Claude Code's an asterisk. A new tab comes right after the one you opened it from. A terminal
stays in the group it was opened in, wherever its shell goes. The groups come in the order you
opened them, and a worktree's right after its project's, labelled with both names. Each VM's own
terminals, in its home folder, and its Orca come last, in a group with the VM's name. The first nine
tabs after Projects show the digit that Alt takes to them. The tooltip names the VM and the whole
folder. A click on a group's label shows its first tab, and again its next.

Up to 0.2, the tabs were in a title bar at the top. From 0.3 on there is none: drag the window by
Horda's name above the tabs, or by any empty place left of or below them; a double click there
maximizes it. From 0.3 on, Horda starts maximized; the same double click, or the button above the
tabs, makes the window smaller. It doesn't remember its size. The tabs fade while another window has
the focus, as other apps' title bars do on GNOME.

If there are more tabs than fit, turn the mouse wheel over them. The tab you go to comes into sight
by itself. A bell or a speech bubble at the top or the bottom says that a tab further that way rang
its [bell](#a-bell) or [waits for you](#working-waiting-or-done); a click on it scrolls there.

### Make the tabs wider or narrower

From 0.3 on, drag the edge between the tabs and the page, where the pointer becomes a double arrow:
wider, long titles and what an agent is at are cut less; narrower, the page has more room. They take
half of the window at most. A double click on the edge makes them as wide as at first. Horda starts
again with the width you gave them, and in a window too narrow for it they take less until there is
room again.

### Collapse the tabs

From 0.3 on, Alt+Q, or the button beside Horda's name, collapses the tabs to a narrow strip, for
when the page needs the width, as with the window on half of the screen; the same again expands
them. The strip has the icon of each tab, with its digit, and two letters for each group: `hg` for
`horda-gateway`, `sh` for `shop`, and for a worktree those of its own name. The tooltip has the
rest. There is no `×` in the strip: close a tab with the middle button or Ctrl+Alt+W. Nor are there
the window's buttons, which leaves more room for tabs: use your desktop's keys, or expand the tabs.
Drag the window by the gap under the strip's button; a double click there maximizes it. Expanded, the
tabs are as wide as before. Horda starts again with the tabs as you left them.

### The action menu

The action menu, Alt+T, opens beside the tab you are in; a right click on a tab shows that tab and
opens the menu beside it. Its keys open each kind of tab: T a terminal, in the folder of the tab you
are in, I the code-server of a terminal's project, G lazygit, C Claude Code, F [Files](files.md), W
a [worktree](worktrees.md) and S the [skills](#skills) of the VM's coding agents. It also closes the
tab or its project, deletes a worktree, goes to Projects, collapses the tabs and opens the
preferences, each with its keys, so it reminds you of them. What the tab can't do is greyed out. In
the menu, the last of an action's keys alone does it, with Alt held or without, so Alt+T twice opens
a terminal, and so do Enter on a line and a click; closing the tab takes all of Ctrl+Alt+W, as W
alone is the worktree. Any other key of Horda's closes the menu and does what it does elsewhere.
Escape closes it.

### Close a tab

Close a tab with its `×`, which shows on the tab you are in and on the one under the pointer, with
Ctrl+Alt+W, or click it with the middle button; a whole group with Close Project in the action menu.
The tab before it in its project is shown then, or the one after it if it was the first; another
project's only once its own has no tab left.

### After a start of Horda

Once Horda starts again, every terminal in a running VM has its tab again, and the projects they
were opened in their `IDE` too, which loads once you look at it. A project that had only its `IDE`
open is in Recent.

## Terminals

### lazygit and Claude Code

Both open from the action menu, with G and C, in the folder of the tab you are in, each in a tab of
its own, another with each C; the VM's login shell has to find them, as `~/.local/bin` is for
Ubuntu's. Claude Code starts as it is, with the VM's own settings, and a terminal where you start it
by hand gets its icon too, with tmux 3.9.

### Terminals from elsewhere

A terminal session that you started in a VM without Horda, by hand or [on your phone](herdr.md), gets a
tab too: as Horda starts, as you come back to its window from another, and as you show Projects.

### Working, waiting or done

An icon after a terminal's title says what its program says it does, as Claude Code, OpenCode and
Codex do with the Program Status Protocol, OSC 7501; its tooltip says it too, and what for. From 0.2
on, a wheel turns while it works, and what it is at, such as Claude Code's current step, is in small
letters under the title, from 0.3 on over two lines if need be; the tooltip has all of it. A speech
bubble, up to 0.2 a question mark, says that it waits for you, until you answer. Done stays until you
look at the tab, as the bell does. This needs tmux 3.9 or later in the VM, which passes it on; with
an older one, a toast says so once. With [herdr-core](herdr.md), it always works.

### A bell

A bell on a terminal's tab, after its title, says that a program there rang the terminal's bell, as
Claude Code does when it waits for you, once it is told to: put `"preferredNotifChannel":
"terminal_bell"` into the VM's `~/.claude/settings.json`, or pick it in Claude Code's `/config`. The
bell stays until you look at the tab: until it is shown while Horda's window has the focus. One rung
while Horda was closed shows once it starts again; one rung early in a suspend is lost. From 0.3 on,
the tab of [Files](files.md) gets a bell too, when a copy asks whether to replace a file. While
another app has the focus, a desktop notification tells of it too, one for each tab, titled as the
tab is, or with what the copy asks; they go once Horda has the focus again, and a click on one shows
its tab. GNOME holds a notification back while a full-screen app, such as a video, is in front,
until it leaves full screen; the preferences can make it a critical one, which GNOME shows over the
video, and through Do Not Disturb.

### Select a rectangle

A rectangle in a terminal is selected with Ctrl+Shift and a drag, as Ctrl and a drag do in GNOME
Terminal and Alacritty. What it copies leaves out the indent that its lines share, the spaces at
their ends and the blank lines above and below them, so that indented code copies as it was written.

### Skills

S in the action menu opens the folder of your own skills in the VM of the tab you are in, or of the
row you are at in Projects. It opens as a project does, with what the preferences say, and S again
goes back to it. Projects doesn't list that folder, as it is hidden. Horda takes the first of these
that the VM has: `~/.claude/skills`, Claude Code's; `~/.agents/skills`, which Codex and most others
read; `~/.config/opencode/skills`, `~/.gemini/skills`, `~/.copilot/skills` and `~/.cursor/skills`.
A project's own skills are in the project.

## Links and paths

- **A link** in code-server opens in your normal browser, also one in an extension's panel, such as
  Claude Code's chat. A link to an app that runs in the VM, such as the `localhost:8080` that a web
  app opens as it starts, opens there too, at a port of Horda's that leads to the app: between
  10000 and 19999, the same one each time, and open to the other users of the client machine, as with
  `ssh -L`. A folder that code-server opens in a new window, such as a worktree's, opens in a tab of
  its own group. A download is refused: copy the file with
  [Files](files.md).
- **A web address in a terminal** opens in your normal browser with Shift and a click, as in
  Alacritty: with Shift held, the one under the pointer is underlined and the pointer becomes a
  hand. Only `http` and `https`; a full stop or a bracket after it stays out. One at the VM's
  `localhost`, such as the `http://localhost:5173/` that a web app's server prints, opens at a port
  of Horda's that leads to the app, as a link from code-server does. Shift and a drag still select.
- **A link that a program puts behind its text,** such as Claude Code's `PR #11`, is underlined
  under the pointer without Shift. A click on it opens nothing yet: a popup spells its address
  out, and its Open button opens it. A link to a web page whose text is its very address opens at
  once, as you have read what opens. An address with anything funny in it, such as a user name
  before its host or characters that turn text around, opens not at all; the popup says why.
- **A file's path in a terminal,** such as that of a picture Claude Code made, opens in the IDE tab
  of the terminal's group with Shift and a click, and Horda shows that tab. With Shift held, the one
  under the pointer is underlined, as a web address is. The path starts at `/`
  or `~/`, and the file can be anywhere in the VM; or it is relative, such as `src/app.py` or
  `README.md`, to the folder that the terminal is in now or to the project's. With `:42` after it,
  the editor goes to that line.

## Preferences

Preferences is the button at the bottom of Projects, or Alt+T and then `,`. They say what a
project opens with; whether tmux keeps the terminals or, from 0.2 on, [herdr-core](herdr.md);
whether Ctrl+Tab changes the tabs in place of Alt with the arrows; whether a bell shows a desktop
notification, and a critical one; from 0.3 on, whether Horda
[looks for newer releases](install.md#update) of its own; and whether Chromium draws code-server's
pages with the GPU, from Horda's next start, should a page glitch or the GPU's memory fill up. Escape
closes them.

## About

From 0.2 on, About, beside Preferences, says which Horda runs: its version, the commit it was built
from and that commit's day, and its Qt and Chromium; from 0.3 on, also whether a newer release is
out. Name them when you report a bug: the lines can be selected and copied. After an update, the old
Horda runs on until you quit it, and About says so.
