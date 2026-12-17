# A booting VM is tried again past sshd's shut-out, and said to be starting

Horda waits for a VM's lease as the sign that it has booted, then connects. The lease is a weak
sign, forged or not: Ubuntu's cloud image takes it in the initramfs (`R_libvirt_spoofing`), well
before sshd lets anybody log in, and each login refused meanwhile has the VM's sshd shut out the
box's address for a while, 20 seconds after two refusals, every computer that goes through the box
included (`R_sshd_boot`). The row tries again after 2, 4, 8… seconds, so the second refusal earns
the shut-out, and meanwhile the window shows ssh's `kex_exchange_identification: read: Connection
reset by peer`.

## Decided (2026-12-15, with keys-behind-clean-traffic)

- The tries are few and spaced past the shut-out.
- The window says the VM is still starting rather than showing ssh's reset.

## Decided (2026-12-16, with the Terminal button)

- A VM's Terminal, and Alt+T and then T on its row in Projects, start a VM that is off, and the terminal tab
  waits until sshd lets it in, as a code tab does for a folder of an off VM. Until then, an off
  VM's row has Start alone, and Alt+T and then T on it say that the VM is off (`Window._open_terminal_in`,
  `D_vm_upkeep`).

## Open

- `Q_young`: until when is a VM "still starting": since the box first reported it running, or since
  its lease appeared? A VM that runs for hours and then resets connections is something else.
- `Q_where`: the row, the terminal tab and code-server each try again on their own schedule
  (`vm_row.RETRY_SECONDS`, `terminal_tab.RETRY_SECONDS`, `code_server.RETRY_SECONDS`); which of them meet a
  booting VM, and does one schedule serve all three?
