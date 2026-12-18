# Bugs in Files, found by the review of PR 21

From 2026-12-18, on `f7669e7`; the panes changed sides in `35e702e`, which fixes none of these. The
design holds (`D_files_tab`): what is weak is what happens after a lost connection, Stop or a full
disk. CI is green, so no test covers any of them. Nothing was tried against a real VM.

**[run]** was reproduced, with the branch's own classes: over a pipe to this computer's
`sftp-server`, or in the real window. **[read]** follows from the code alone. The fixes are
proposals, and only the one that says so was tried.

## Before merging

1. **A lost connection leaves the tab dead** [run]. `There._lost` closes ssh's stdin, and then the
   `finally` in `read` and `entries`, or the `except` in `write`, sends a CLOSE through
   `_close_quietly`: `ValueError: write to closed file` takes the place of Lost. So the window says
   that Horda hit a bug, `FilesTab._lose` never runs, each later listing fails the same way, and a
   `.horda-….part` stays on this computer. Fix: `_write` raises Lost once the connection is lost.
   To see it: kill `there._ssh` in the middle of a copy from the VM, and list a folder after it.
2. **Stop in a copy from the VM can hang the tab** [run]. Nobody closes the generator of
   `There.read`: the traceback of Stopped keeps it until the main loop drops the error, and its
   `finally` then sends the CLOSE from the main thread, while the worker lists the folders again.
   Both count up `_asked`, so one waits for an answer that was thrown away. The CLOSE came from the
   main thread every time, and the worker hung for good after the 46th Stop in a loop. Fix:
   `contextlib.closing` around `source.read(…)` in `Job._file`.
3. **On a full disk in the VM, half a file replaces a whole one** [run]. With both panes the VM's,
   `Job.within` moves each temporary that exists over its target, though its `cp` failed, and counts
   it as copied. Fix: move only those whose own `cp` went well, and remove the others. To see it: a
   tmpfs of 2 MiB as the target, in `unshare -rm`.
4. **A copy that ends in the background takes the keys** [run]. `FilesTab._uncover` gives the focus
   to the pane when `had_keys`, which is true in a hidden tab too. What the user types in the tab
   that shows then goes to the hidden list, where F8 and then Enter deletes. Fix: set the focus only
   if the tab is visible.
5. **F6 deletes empty folders that it didn't move** [run]. If a folder can't be made, as a file has
   its name at the target, `Job.across` goes past what is in it without keeping the folders there,
   and `_clear` removes the empty ones. Fix, tried: `kept.add(step.source)` beside
   `closed.add(step.target)` under `if into in closed`.
6. **A private file becomes readable by others** [run]. `Here.write` and `There.write` make it with
   0666 less the umask, as an `Entry` has only the executable bit: an ssh key of 0600 arrives as
   0644, both ways, and after F6 that is the only copy. New folders lose their mode too. Fix: the
   permission bits in `Entry`, less the executable ones on this computer.
7. **This computer's pane stays blank if its last folder is gone** [run]. The constructor lists it
   with `_list`, which gives up, and the warning goes with the banner as the VM connects. Ctrl+R and
   F5 do nothing, and the next start is the same. Fix: `_list_nearest`, as `_turn` has it.

## After that

8. **Stop leaves half a copy in the VM, and doesn't say so** [run]. `FilesTab._stop` interrupts again
   each second, and `There.interrupt` ends whatever runs by then: the `rm -rf` with which
   `Job.within` cleans up. Fix: interrupt only what was under way at the Stop; say so if the
   clean-up fails.
9. **"Stop and close" leaves half a file in the VM** [run], and so does closing the window.
   `closeEvent` ends the connection before `Job._discard` can use it. Fix: a moment for the clean-up
   first, as `_stop` has `STOP_SECONDS`.
10. **`mv` between two of the VM's file systems can leave half a file under the real name** [read],
    after Stop, a lost connection or a full disk, with the file that was there gone. Fix: by way of
    the `_beside` name, as for a copy.
11. **A file's text that comes late takes the place of a copy's card** [run]. F3 on a slow network,
    then F5 and Enter: the copy can't be seen or stopped, Escape frees the panes under it, and a
    second F5 overwrites `_job`. Fix: `_view` drops what comes while a job or another card is there.
12. **Files can go into another folder than the question said** [read]. `_copy_now` takes
    `target.folder` at the yes, and a listing under way may have changed it since the question. Fix:
    take it in `_copy`, with the paths.
13. **F2 damages a name with a character that Horda doesn't show** [run]. The line to edit starts as
    `readable(entry.name)`, so the narrow space in the name of a Mac's screenshot is written back as
    U+FFFD; so are a no-break space, joined emoji and bytes that aren't UTF-8. Fix: start from the
    real name, through `os.fsdecode` and `os.fsencode`.
14. **A VM can fill this computer's memory with a listing** [run]. `_checked` has no limit to a
    name's length, so each of `MOST_ENTRIES` may be half a MiB. Fix: refuse a name of more than 255
    bytes.
15. **An SFTP server that fails after its greeting is called again without a pause** [read].
    `_open` sets `_failures` to 0 before anything was listed, so each try waits
    `RETRY_SECONDS[0]`, 0 s. Fix: only after a first listing, or as TerminalTab with
    `STEADY_SECONDS`.
16. **An error names Horda's temporary file** [run]: `.horda-….part: Permission denied`, so nobody
    knows which file wasn't copied. Fix: the target's name, in `Job._file`.
17. **The count is wrong** [run]. `Job.delete` and `Job.within` set `progress.files` to what was asked
    for, also when the command failed, and leave it at 0 after Stop, though some are gone. Fix: leave
    the number out where the VM does the work by itself.

## Small ones

18. **Stop doesn't stop a move to the Trash** [run], not even one that hasn't begun: `Job.delete`
    doesn't look at `stopped`, nor does `Here.trash` between its batches.
19. **A question answered after a suspend** [read]: `_delete`, `_rename` and `_make_folder` keep the
    `There` from before it, so they fail, and `_lose` ends the new connection too. `_copy_now` asks
    for it again, as they should.
20. **In a folder whose name isn't UTF-8** [read], a terminal starts in the home folder, as
    `shell._into` encodes it with `errors="replace"`, where `os.fsencode` would do; and code-server
    ends in a bug, as `quote` in `CodeServer.query` takes no surrogates.
