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

## Open

- `Q_young`: until when is a VM "still starting": since the host first reported it running, or since
  its lease appeared? A VM that runs for hours and then resets connections is something else.
- `Q_where`: the row, the terminal tab and code-server each try again on their own schedule
  (`vm_row.RETRY_SECONDS`, `terminal_tab.BOOT_RETRY_SECONDS`, `server.RETRY_SECONDS`); which of them meet a
  booting VM, and does one schedule serve all three?
