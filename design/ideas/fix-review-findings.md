# Fix what the review of the first code-server version found

What is left of 23 problems, found on 2026-12-14 by reviewing commit `f2aa69d`, whose tests all
pass. Each says what goes wrong, then the fix that was proposed. They were reproduced or measured
unless marked *not reproduced*. Delete an entry once its fix and a test for it are in, and the file
after the last.

Suggested order: the sections from top to bottom, one commit each.

## Smaller

- **Start can stay disabled at "starting…"** if the VM ends before the box's next report: the state is
  off before and after, so `VMRow.update` returns early. *Fix:* reset the row at the first report after
  a start, whatever it says.
- **A refused download can replace the page** with "code-server doesn't answer", if a normal link turns
  into a download; the test covers only `<a download>`. *Fix:* `CodeTab._load_failed` also ignores
  `WebKit.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE`.
