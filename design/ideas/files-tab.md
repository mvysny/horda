# What is left of the Files tab

The first version is there: `D_files_tab`, `R_sftp`, `horda/ui/files_tab.py`.

## The promise it changes

"It opens tabs and never looks inside them" rules out a file tree, and Files is close to one. The
promises are the owner's to write; proposed:

> **It opens tabs and never looks inside them.** No agent chat, no diff viewer, no editor: those are
> programs in the VM that a tab shows. Horda itself does only what needs both sides, such as copying
> files between this computer and a VM.

Links that open in the browser, an app's port and a bell's notification are of that kind already.

## If it bites

- **Typing in a terminal lags while a big file is copied:** not measured, the owner's call,
  2026-12-18. The copy shares one connection with the VM's terminals, and one of its own would help
  only in part, as all of a box's go through the box's (`D_shared_connections`). Fewer requests under
  way (`sftp.AHEAD`), or a limit to the speed, come first.
- **Many small files are slow over a slow network:** each takes about four round trips, one after
  the other.
- **A file copied loses its time,** and has the time of the copy.
- **A question waits unseen:** whether to replace a file, asked while another tab is shown. A bell on
  the tab, as a terminal's, would tell (`TabView.ring`).
- **The tab doesn't come back when Horda starts again:** it has no session in the VM to be found by.
