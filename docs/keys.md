---
title: Keys
nav_order: 10
---

# Keys

| Keys | Where | What they do |
|---|---|---|
| Alt+1 to Alt+9 | any tab | show the tab that shows the digit, the first to the ninth after Projects |
| Alt+0, Alt+Home | any tab | show Projects, with the focus in its search |
| Alt+Left, Alt+Right | any tab | show the tab before or after, up to the first or the last; Ctrl+Shift+Tab and Ctrl+Tab if the preferences say so |
| Ctrl+Alt+W | a folder | closes the tab, as its `×` does |
| Alt+Q | any tab | from 0.3 on, collapses the tabs to a strip of icons, or expands them |
| Ctrl+= or Ctrl++, Ctrl+- | any tab | zoom every code-server page in or out, as a browser does; Projects stays as it is |
| Ctrl+0 | any tab | zooms the pages back to 100 % |
| letters | Projects | go into the search, also while a button has the focus |
| Enter | the search | opens the first match, once all running VMs have answered |
| Tab, then Up and Down | the search | go to the matches, or to the recent folders, and through them; Enter opens one |
| Delete | a recent folder | takes it off Recent, as its `×` does |
| Alt+T, then T | a folder or a VM in Projects | opens a terminal in that folder, or in the VM's home folder, in its group |
| Alt+T, then R | Orca | pairs its page with it again |
| Alt+T, then I or C | a folder in Projects | opens its code-server, or Claude Code in it, and nothing else of it |
| Alt+T, then S | a tab of a VM, or a row in Projects | opens the skills of the VM's coding agents, such as `~/.claude/skills`, as a project |
| Escape | Projects | empties the search and goes back to the recent folders |
| Tab, Enter, Backspace | Files | go to the other pane, into the folder or to the file's text, and to the folder above |
| Right, Left | Files | from 0.3 on, go into the folder, and to the folder above |
| Insert, Space, Shift+Up, Shift+Down | Files | mark the file, or take the mark away, and go on; Ctrl+A marks all, and Escape none |
| F2, F3, F5, F6, F7, F8 | Files | rename, view, copy, move, make a folder, delete |
| Alt+., Ctrl+R | Files | hide or show the hidden files; list both folders again |
| Alt+T | any tab | opens the action menu beside the tab: what can be done there, each with its key, such as T for a terminal and I for code-server |

Horda takes these keys and no others. Every other key goes to the page in the tab, so Ctrl+Tab,
which flips back to the editor used before, Ctrl+Page Up, Ctrl+Page Down and Ctrl+W belong to
code-server, and so does Shift+Alt with the arrows, which shrinks and expands its selection.
Neither gets the ones above. The preferences can give Ctrl+Tab to changing the tabs, in place of
Alt with the arrows, which then go to the page. Alt+0 to Alt+9 and Ctrl+0 go by the
key's place on the keyboard, not by what it types: on a French or Czech keyboard they need no
Shift. Ctrl+= and Ctrl+- go by what the key types, with Shift or without.
