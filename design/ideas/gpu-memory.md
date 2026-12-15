# The GPU's memory fills up while Horda runs

On the owner's older laptop, an AMD Renoir iGPU, `free` showed 16 of 29 GiB used and no process to blame. Most of it
was `GPUReclaim`, 13.4 GiB, TTM's pool of freed GPU pages (R_gpu_memory). Its owner had never seen
that before Horda. The pool stays after Horda quits, as it would whoever filled it, and
`drop_caches` empties it.

Seen on 2026-12-15, with Horda, a mail client and a browser open:

- `GPUActive` 434 MiB, `GPUReclaim` 6.5 GiB; 14 GiB used, 14 GiB available.
- The largest process was a `WebKitWebProcess`, 1.4 GiB resident, then the mail client with 0.9
  GiB. Whether a process's resident memory includes its GPU buffers: unknown.
- Later, with `GPUReclaim` at 7 GiB, the GPU buffers each process held, GTT and VRAM together, by
  the list below: three `WebKitWebProcess`es 1014, 515 and 463 MiB, GNOME Shell 804, the browser's
  two largest 262 and 226, the mail client 187, Horda's own process 95, the terminals 59 and 49. The
  browser and the mail client are built on Gecko, not WebKit, and `pstree` put the largest web
  process under Horda. They started at 07:41, the first with Horda, 09:08 and 09:34; why the later
  two, as a new tab or a restart: not known, since Horda logs neither.

The pool keeps no owner, and the list tells what each process holds now, not what it freed. The
browser and GNOME Shell draw with the GPU too, and so does GTK in Horda's own process, for the
window and the terminals. The kernel is new: it has counters that came into Linux only in 2026-04.
The pool filled on both of the owner's laptops, so it isn't one chip's doing.

## With the GPU and without, 2026-12-15

Both on the owner's newer laptop, a Radeon 890M:

- With the GPU, Horda ran about two hours without a suspend, and the pool reached about 7 GB.
- With the preferences' "Draw pages with the GPU" off (R_webkit_gpu), one code tab with three
  Claude Code chats: `GPUActive` 252 MiB, `GPUReclaim` 27 MiB. Its owner found the page snappier,
  with no stutter and no slowing down.

By this one pair, it is WebKit drawing the pages with the GPU that fills the pool, not GTK or the
kernel, which stayed the same, and it needs no suspend to do it. Not noted: how long the second run
was, and what else was open in each.

## A suspect: the page starts anew

A code tab ends its web process whenever ssh's connection to the VM drops, as after each suspend,
and loads the page in a new one once ssh is back (D_code_server_password). It does the same when
the tab is unrealized: closed, or dragged out of the bar. Each time, the old process's buffers go to
the pool, up to a GiB by the list above, and the new process draws the page anew. A new buffer takes
fresh pages before the pool's smaller ones (R_gpu_memory), so the pool may grow with every restart.

The run with the GPU above had no suspend, so restarts are at most part of it; whether a tab was
closed or dragged out meanwhile is not known.

## How to tell

1. Each process's GPU buffers in MiB, GTT then VRAM, from its `fdinfo` (R_gpu_memory), taken every
   few minutes while Horda runs. A buffer that WebKit's process shares with Horda's counts in both.
   Only GTT comes from the pool: on an iGPU, VRAM is RAM that the firmware set aside at boot.

   ```sh
   for p in /proc/[0-9]*; do
     awk -v name="$(cat $p/comm 2>/dev/null)" -v pid="${p##*/}" '
       FNR == 1 { id = "" }
       /^drm-client-id:/ { id = $2 }
       /^drm-memory-(gtt|vram):/ && id != "" && !((id, $1) in seen) { seen[id, $1]; kib[$1] += $2 }
       END {
         gtt = kib["drm-memory-gtt:"] / 1024; vram = kib["drm-memory-vram:"] / 1024
         if (gtt + vram) printf "%7.0f %7.0f  %s %s\n", gtt, vram, pid, name
       }
     ' "$p"/fdinfo/* 2>/dev/null
   done | sort -rn | head
   ```

   Its sum of the two worked on amdgpu's own `fdinfo` (2026-12-15); the split, only on made-up
   files.
2. Whether a restart fills the pool: note `grep GPU /proc/meminfo` and the list, end a code tab's
   page and let it load again, by suspending the laptop and waking it, or by closing the tab and
   opening it again, then note both again; four times. If `GPUReclaim` grows each time by about the
   old process's GTT and never falls back, the restarts fill it. `pstree -sp <pid>` tells whose a
   web process is, and `ps -o pid,lstart -C WebKitWebProcess` when each started.
3. Empty the pool with `echo 2 | sudo tee /proc/sys/vm/drop_caches`, close the browser, and work
   for an hour in code tabs only, noting `grep GPU /proc/meminfo` and the list above. Then the same
   with terminal tabs only. If the pool grows only with code tabs, it is WebKit.

## If it is WebKit

- **Whether it matters at all.** The shrinker gives the pool back when memory runs short, so it may
  only look full. Try: with the pool at several GiB, fill the RAM with something else and watch
  whether `GPUReclaim` falls before swap fills up.
- **If it is the restarts:** keeping the port, as D_code_server_password weighs, would let the page
  live through a drop, and only closing a tab would end it.
- **What WebKitGTK offers:** drawing a page without the GPU, which the preferences' "Draw pages
  with the GPU" turns off from Horda's next start (R_webkit_gpu); step 3 with it off tells whether
  the pool still grows. Also freeing what a hidden tab drew, and what each costs in speed.
- **A cap for the one computer:** the `ttm` module's `page_pool_size`, on the kernel's command
  line. That is outside Horda.
- **Qt's web view** (`qt-web-view.md`), which the owner is trying in a branch: it draws with the GPU
  too, so the same two hours with it on, against the 7 GB above, tell whether Chromium keeps less.

## On graduation

What the measurements showed goes to R_gpu_memory, or to an R_ entry of WebKit's own; a fix in
Horda becomes a D_ entry.
