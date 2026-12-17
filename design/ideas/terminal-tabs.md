# Terminal tabs, and what they make possible

Alt+T and then T open a terminal tab today: a tmux session in the VM, its login shell in the folder of the tab
it was opened from, or where that terminal's shell is; every session is a tab once Horda starts.
Next:

- **Code tabs back after a restart**, as the terminals are. They have no session in the VM to find,
  so they would come from the saved state.
- **A bell rung while no Horda was attached** marks its tab too, as after a suspend; D_bell says it
  is lost today. tmux keeps it as `#{window_bell_flag}` until an attach clears it (R_tmux), so
  Horda would read it just before, and its desktop notification follows (D_bell_notices).
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
