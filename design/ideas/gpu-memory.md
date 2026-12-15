# The GPU's memory fills up while Horda runs

On a laptop with an AMD iGPU, `free` showed 16 of 29 GiB used and no process to blame. Most of it
was `GPUReclaim`, 13.4 GiB, TTM's pool of freed GPU pages (R_gpu_memory). Its owner had never seen
that before Horda. The pool stays after Horda quits, as it would whoever filled it, and
`drop_caches` empties it.

Seen on 2026-12-15, with Horda, a mail client and a browser open:

- `GPUActive` 434 MiB, `GPUReclaim` 6.5 GiB; 14 GiB used, 14 GiB available.
- The largest process was a `WebKitWebProcess`, 1.4 GiB resident, then the mail client with 0.9
  GiB. Whether a process's resident memory includes its GPU buffers: unknown.

Not known: whose buffers filled the pool. It keeps no owner, and the browser and GNOME Shell draw
with the GPU too. In Horda, the suspects are a code tab's web process, where WebKit draws the page
with the GPU, and Horda's own process, where GTK draws the window and the terminals. A newer kernel
is a suspect as well: this one has counters that came into Linux only in 2026-04.

## How to tell

1. Each process's GPU buffers, from its `fdinfo` (R_gpu_memory), taken every few minutes while
   Horda runs. A buffer that WebKit's process shares with Horda's counts in both.

   ```sh
   for p in /proc/[0-9]*; do
     awk -v name="$(cat $p/comm 2>/dev/null)" -v pid="${p##*/}" '
       FNR == 1 { id = "" }
       /^drm-client-id:/ { id = $2 }
       /^drm-memory-(gtt|vram):/ && id != "" && !((id, $1) in seen) { seen[id, $1]; kib += $2 }
       END { if (kib) printf "%7.0f MiB  %s %s\n", kib / 1024, pid, name }
     ' "$p"/fdinfo/* 2>/dev/null
   done | sort -rn | head
   ```

   Tried only on made-up `fdinfo` files, not on amdgpu's own yet.
2. Empty the pool with `echo 2 | sudo tee /proc/sys/vm/drop_caches`, close the browser, and work
   for an hour in code tabs only, noting `grep GPU /proc/meminfo` and the list above. Then the same
   with terminal tabs only. If the pool grows only with code tabs, it is WebKit.

## If it is WebKit

- **Whether it matters at all.** The shrinker gives the pool back when memory runs short, so it may
  only look full. Try: with the pool at several GiB, fill the RAM with something else and watch
  whether `GPUReclaim` falls before swap fills up.
- **What WebKitGTK offers:** drawing a page without the GPU, or freeing what a hidden tab drew, and
  what each costs in speed.
- **A cap for the one computer:** the `ttm` module's `page_pool_size`, on the kernel's command
  line. That is outside Horda.
- **Qt's web view** (`qt-web-view.md`) only if Chromium is shown to keep less: it draws with the
  GPU too.

## On graduation

What the measurements showed goes to R_gpu_memory, or to an R_ entry of WebKit's own; a fix in
Horda becomes a D_ entry.
