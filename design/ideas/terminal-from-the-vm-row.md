# A Terminal button on the VM row, in the VM's home folder

The VMs need looking after by hand: a daily update script in `~`, a package to install, a login,
dotfiles. Today a terminal opens only from a tab of that VM, in that tab's folder, so the owner
first opens some project's code-server, then Alt+T, then `cd`.

## Decided (2026-12-16)

- **A terminal, not an update manager.** An update script talks to the user: sudo's password, the
  package manager's "continue?", what it upgrades, whether a reboot is needed. Horda would show a
  terminal for it anyway, and knowing when a VM was last updated would mean reading the VM's own
  package logs, which differ by distro. Horda opens tabs and never looks inside them. The script is
  the owner's, and Horda knows nothing of it.
- **The button is called "Terminal",** in words like Start and Shut down. Not "maintenance": in
  Horda's words the *box* is the host the VMs run on, and the tab serves more than updates.
- **One terminal per VM, per click.** No "a terminal in every VM" in the box's ⋮ menu.
- **No terminal on the box itself:** the owner reaches it with plain ssh.
- **It opens in `~`,** not in a project: a script there may call its neighbours as `./other`.
  `TerminalTab(vm, "", master)` does it already, and names the tab `~`.
- **At the end of the tab bar,** as a code tab from Projects opens.

Already true, and why a terminal suits an update: the tmux session outlives Horda's end, a suspend
and a dropped network, and comes back as a tab; closing the tab asks first if anything besides
the shell runs. A reboot ends the VM's sessions, so their tabs say so. An update that restarts
code-server drops the VM's code tabs for a moment; code-server's page should connect again by
itself. *Untested in Horda.*

## Steps

1. The **Terminal** button on the row of a running VM.
2. **Alt+T on the Projects tab** opens a terminal at the selected row: a VM's row in `~`, a
   folder's row in that folder. Alt+T does nothing on Projects today ("no VM").
3. **On a VM that is off,** Terminal starts it, and the tab waits until sshd lets it in. This is
   `booting-vm-retries.md`: a booting VM's sshd shuts out the box after two refused logins, and
   its `Q_where` asks whether the terminal tab's retries can wait out a booting VM. Step 3
   comes with that idea.

## Open

- `Q_off_button`: until step 3, does an off VM's row show Terminal greyed out, or only Start?
- `Q_select`: can the Projects tab's selection reach a VM's row from the search, or only folder rows?
  Step 2 is no use if Down and Up never land on one.
