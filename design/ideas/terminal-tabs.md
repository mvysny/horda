# Terminal tabs, and what they make possible

Alt+T and then T open a terminal tab today: a tmux session in the VM, its login shell in the folder of the tab
it was opened from, or where that terminal's shell is; every session is a tab once Horda starts.
Next:

- **Code tabs back after a restart**, as the terminals are. They have no session in the VM to find,
  so they would come from the saved state.
- **A bell rung early in a suspend** marks its tab too; D_bell says it is lost today. tmux counts
  the dead connection as attached until the VM's sshd gives it up, so it keeps no flag (R_tmux).
  Horda would let go of its terminals as logind says that the suspend comes, `PrepareForSleep` with
  true (R_logind_sleep), and connect again on waking. To be in time, it would hold a delay lock of
  logind's, which puts each suspend off by a moment.
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
