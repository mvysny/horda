# A VM gets an Orca button: Orca's server in the VM, its page in a tab

The owner's idea, 2026-12-25: help the user to try Orca. Horda installs it in the VM the official
way, does the pairing, and from then on the VM has an "Orca" button. The page comes through the
Gateway's port forwarding.

Tried on 2026-12-25 with Orca 1.4.322 in VMs of Ubuntu and Fedora, its page in Qt WebEngine and in
Horda's Flatpak: `R_orca_serve` has what it does. Not tried: the way through a real Gateway, for
which ssh's `-L` stood in, and updating Orca.

**Decided (owner, 2026-12-25):** Orca opens in a tab of Horda's, not in the normal browser. The README
lists the commands that install it, and the user runs them in a terminal that Horda opens in the VM,
which keeps the user in charge. Horda installs nothing.

## In short

- **It works, and the pairing needs no help from the user.** One command over ssh gives a link for
  the port that Horda forwards; the page takes it and stays paired.
- **Horda has to make that link.** The one that Orca prints names Orca's own port, and Horda
  forwards to another (`D_app_ports`), so the page opens and can't connect. So Horda adds something
  here that the user can't easily do by hand.
- **The Gateway needs no change:** `port <uuid> 6768` is all.
- **There is no official script,** only packages. The one that has the page is the whole desktop
  app: 266 MB to download, over 1 GB installed, and about 1 GB of memory with nothing going on. The
  small server, 72 MB, comes without the page.
- **The commands work as they are below,** on both distributions, and Orca is there again after the
  VM restarts.

## Does it belong in Horda?

By `D_purpose`, yes: Orca is a program in the VM that does what programming needs, and a tab shows
it, as it shows code-server. `D_own_launcher` turned Orca down as the app on the host that reaches
into every VM. This is the other way round: one Orca in each VM, which knows of no other VM.

What changes is the README's "Why yet another agentic IDE?", which names Orca as a rival.

## What it does to safety

- **The host:** nothing new. The page runs in Chromium's sandbox as code-server's does, with the
  VM's own profile, its downloads refused and its links as `D_links` has them.
- **The link is a shell in the VM,** as code-server's password is. Horda gets it on ssh's stdout and
  loads it in its own tab. In the normal browser it would go through `xdg-open`'s arguments, which
  other users of this computer can read.
- **Orca listens to the whole network by default.** The README's command gives it `--bind 127.0.0.1`. One
  that is set up otherwise gets the toast that code-server gets (`D_exposed_code_server`).
- **Orca Cloud is a way into the VM past the Gateway,** once the user signs in there from the VM.
  The user's to decide; the README should say it.
- **It releases about daily, from one company's GitHub,** and the packages come from no repository.
  In a VM the harm ends at the VM.

## How it could work

1. **Is it there?** As the VM's row asks for its folders, it asks for `orca-ide` too, by the login
   shell as for lazygit (`D_lazygit`). If it is there, the row has the button. So nothing is
   remembered, and an Orca installed by hand gets a button as well.
2. **The click** opens a tab, which starts a VM that is off, as a code tab does. It reads the
   server's port from `orca-runtime.json`, the port alone and not the token beside it, checks that
   it is a number, and forwards it with `Way.dig` to `app_port(vm, port)`, the same one each time.
3. **Pairing,** if this VM's profile isn't paired at that port: `orca-ide pair --address
   127.0.0.1:<here> --json`. Horda builds the address itself and takes only what follows `#pairing=`
   from the answer, once it is checked to be URL-encoded text.
4. **The tab** is a code tab without code-server: the banner, the wait, a page for each connection,
   the sandbox check, the links. Those come out of `CodeTab` into a widget that both use; the login
   stays in the one and the pairing in the other.
5. **No server yet:** it takes up to half a minute after the VM starts, and `pair` can't tell that from
   none at all. So the tab asks again every few seconds, and says that Orca is starting while
   `systemctl --user is-active orca-serve` says so, otherwise that it doesn't run.

The page connects again by itself after a cut, so the tab can keep it, as `D_page_stays` has it.

## What the README would say

Under the setup of a VM, beside lazygit and Claude Code:

> if you want its tab, [Orca](https://github.com/stablyai/orca), an IDE for agents, with 1.5 GB of disk
> and 1 GB of memory to spare, and `git`. Click Terminal in the VM's row and run, with the newest
> version from [its releases](https://github.com/stablyai/orca/releases) in place of 1.4.322:

```
# Ubuntu
curl -fLO https://github.com/stablyai/orca/releases/download/v1.4.322/orca-ide_1.4.322_amd64.deb
sudo apt install ./orca-ide_1.4.322_amd64.deb
# Fedora
sudo dnf install https://github.com/stablyai/orca/releases/download/v1.4.322/orca-ide-1.4.322.x86_64.rpm

# both: runs Orca from now on, also after the VM restarts
loginctl enable-linger
orca-ide serve service install --port 6768 --bind 127.0.0.1
```

> `127.0.0.1` keeps other machines out; Orca would listen to all of them otherwise. Horda logs you in.
> Signing in to Orca Cloud there opens a way into the VM that doesn't go through the Gateway.

To update: `systemctl --user stop orca-serve`, the first command or two again with a newer version,
and `systemctl --user start orca-serve`. From Orca's docs, not tried.

"Nothing of Horda's is installed in a VM" holds, as Orca is the user's tool, installed by the user.
The README text goes in with the tab: without it, the user can't get at the page (the link, above).

## Open

- `Q_paired`: how does Horda know that the page is still paired, without looking into it? Pairing at
  each opening works, but leaves two more devices in Orca's list each time. I lean towards Horda
  remembering the port at which it paired each VM, and "Pair again" in the tab's menu.
- `Q_place`: Orca shows all of a VM's projects, and Horda's tabs come in groups by folder
  (`D_tab_groups`). The group of the VM's home folder, as for its terminal? A folder's row could
  give Orca the project first with `orca-ide repo add`, but nothing opens the page at it.
- `Q_key`: Alt+T O is OpenCode's in opencode-tab.md.
- `Q_general`: OpenCode and others have pages too. A tab for any port in a VM, with Orca's pairing
  the only special case?
- Upstream: would Orca put the page into the server's tarball? The server has the option for it
  already. That would make the install 72 MB, without root and without GTK.

## What stays apart

Orca's terminals and agents are its own: no tabs of Horda's, no bells and no statuses from them, and
Horda's tmux sessions aren't in Orca. Its worktrees are in `~/orca/workspaces/`, not in
`.claude/worktrees/`, so Horda's search should list each as a project of its own (from the source,
not tried).

## Next

Build it: the widget out of `CodeTab`, the tab, the button in the VM's row, and the README. In the
tests a stand-in plays `orca-ide` and its page, as `tests/code_server.py` does for code-server. Then
once by hand with the real Orca behind a real Gateway, in a box of `tests/vms/box`.
