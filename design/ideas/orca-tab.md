# A VM gets an Orca button: Orca's server in the VM, its page in a tab

The owner's idea, 2026-12-25: help the user to try Orca. Horda installs it in the VM the official
way, does the pairing, and from then on the VM has an "Orca" button. The page comes through the
Gateway's port forwarding.

Tried on 2026-12-25 with Orca 1.4.322 in a container, its page in Qt WebEngine: `R_orca_serve` has
what it does. Not tried: a real VM, the systemd service, Fedora's `.rpm`, the Flatpak's Chromium.

## In short

- **It works, and the pairing needs no help from the user.** One command over ssh gives a link for
  the port that Horda forwards; the page takes it and stays paired.
- **Horda has to make that link.** The one that Orca prints names Orca's own port, and Horda
  forwards to another (`D_app_ports`), so the page opens and can't connect. So Horda adds something
  here that the user can't easily do by hand.
- **The Gateway needs no change:** `port <uuid> 6768` is all.
- **There is no official script,** only packages. The one that has the page is the whole desktop
  app: 266 MB to download, 1.2 GB installed, and up to 1.5 GB of memory with nothing going on. The
  small server, 72 MB, comes without the page.
- First step: the button for an Orca that is there already, with the install as commands in the
  README. Then the install.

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
- **Orca listens to the whole network by default.** Set up by Horda, it gets `--bind 127.0.0.1`. One
  that the user set up otherwise gets the toast that code-server gets (`D_exposed_code_server`).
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
5. **No server running:** the tab says so and offers to set up the service.

## The install

"Set up Orca…" opens a terminal in the VM (`D_vm_upkeep`), where the user sees each command and
types sudo's password:

```
curl -fLO https://github.com/stablyai/orca/releases/download/v<version>/orca-ide_<version>_amd64.deb
sudo apt install ./orca-ide_<version>_amd64.deb      # Fedora: sudo dnf install <the .rpm's address>
loginctl enable-linger
orca-ide serve service install --port 6768 --bind 127.0.0.1
```

- **"Nothing of Horda's is installed in a VM" holds:** Orca is the user's tool. But Horda would for
  the first time install something at all; code-server, tmux and Claude Code are the user's to
  install. `D_vm_upkeep` leaves updates to the user because Horda would have to guess the package
  manager, and that is so here too: `.deb` or `.rpm`, amd64 or arm64.
- **Updates** are the same commands again, by hand, about daily if one likes. Only the AppImage
  updates itself, and needs no root; whether it does so as a server with only a browser paired
  wasn't tried.

## Open

- `Q_install`: is the README enough, or does Horda run the commands? I lean towards the README
  first: the button is most of the gain, and works for either.
- `Q_version`: a version that Horda names is stale the next day; the newest is unread by anybody.
  herdr-core.md would pin one and wait two weeks. For trying Orca out, the newest seems fine.
- `Q_paired`: how does Horda know that the page is still paired, without looking into it? Pairing at
  each opening works, but leaves two more devices in Orca's list each time. I lean towards Horda
  remembering the port at which it paired each VM, and "Pair again" in the tab's menu.
- `Q_tab_or_browser`: a tab of Horda's, or the normal browser as for an app (`Apps.open`)? The
  browser is far less code, but keeps Ctrl+N, Ctrl+T and Ctrl+W, which Orca uses, and gets the link
  through `xdg-open`. I lean towards the tab.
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

The experiment on a real VM, `horda-ubuntu` and `horda-fedora` of `tests/vms/vms`: the four
commands, a log out, a restart of the VM, `pair` over the Gateway, and the page in the Flatpak. It
changes nothing in Horda.
