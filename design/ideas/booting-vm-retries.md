# A booting VM is tried again past sshd's shut-out, and said to be starting

Horda waits for a VM's lease as the sign that it has booted, then connects. The lease is a weak
sign, forged or not: Ubuntu's cloud image takes it in the initramfs (`R_libvirt_spoofing`), well
before sshd lets anybody log in, and each login refused meanwhile has the VM's sshd shut out the
host's address for a while, 20 seconds after two refusals, every computer that goes through the host
included (`R_sshd_boot`). The row tries again after 2, 4, 8… seconds, so the second refusal earns
the shut-out, and meanwhile the window shows ssh's `kex_exchange_identification: read: Connection
reset by peer`.

## Decided (2026-12-15, with keys-behind-clean-traffic)

- The tries are few and spaced past the shut-out.
- The window says the VM is still starting rather than showing ssh's reset.

Since 2026-12-22 a terminal tab starts a VM that is off too, and waits for it (`D_vm_upkeep`). Its
tries come every 3 seconds, as a code tab's: Ubuntu 26.04's cloud image, started so on the dev
machine, gave its prompt after 46 seconds, and the tab met no shut-out.

## Plan (agreed 2026-12-30, nothing of it built yet)

`R_sshd_boot` has the measurements: a refused login costs 5 seconds, the fourth in quick succession
brings the shut-out, and tries 5 seconds apart never do. While an installed VM boots, logins are
refused for less than half a second, so the shut-out threatens rather where a VM lacks the host's
key: a terminal tab's tries after 0, 1, 2, 5… seconds should earn it (not tried), and ssh's reset
then takes the place of the advice to put the key there.

- **The Gateway spaces the logins** (`Q_where`), in its own repository, for the owner to review: after a
  refused login, `connect` gives the same answer for a little over 5 seconds without logging in. It
  alone sees the tries of all tabs and client machines, so Horda's schedules stay as they are. It also
  says in plain words what ssh says with a reset or with nothing.
- **The row says "Booting up…"** (`Q_young`), with the reason after it, as the tabs do: from when the
  host reports the VM running after it was off until its first answer, 3 minutes at most. Meanwhile it
  tries every 5 seconds, which alone earns no shut-out with an older Gateway either, then as now. Today
  its tries come at about 0, 2, 6, 14, 30 and 62 seconds, so a VM that is up after 46 waits for the last.
- A VM that ran already when Horda started, or that reboots from inside, isn't said to boot: Horda
  can't tell.
