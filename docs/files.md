---
title: Files
nav_order: 7
---

# Files

Files, F in the [action menu](use.md#the-action-menu), copies files between the client machine and a
VM, as Krusader or Midnight Commander does: the VM on the left, the client machine on the right, in
the folder of the tab you are in, or in the VM's home folder from its row in Projects. F5 copies to
the other pane what is marked, or else what the cursor is on, F6 moves it, and F8 deletes it for
good, once you said yes. F3 shows a file's text; Horda opens no file. The `⇄` turns the right pane to
the VM too, and the VM then copies by itself.

Files dropped on the VM's pane from another app are copied there. Links stay behind on the way to or
from the client machine, and no file from a VM is executable here. To copy from one VM to another,
copy to the client machine first.

Where a file is there already, the copy asks whether to replace it, and waits. If you are in another
tab by then, the Files tab gets [a bell](use.md#a-bell) (from 0.3 on), and in another app, you get a
desktop notification.

A copied file has the time of the copy, not the original's.

A name's colour says what it is, as with `ls`: a folder is blue, a link cyan, one that leads nowhere
red, and a program green.

The rest of its keys are in [Keys](keys.md).
