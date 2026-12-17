# Terminal tabs, and what they make possible

Alt+T and then T open a terminal tab today: a tmux session in the VM, its login shell in the folder of the tab
it was opened from, or where that terminal's shell is; every session is a tab once Horda starts.
Next:

- **Code tabs back after a restart**, as the terminals are. They have no session in the VM to find,
  so they would come from the saved state.
- **More from the bell** that marks a tab (D_bell): a desktop notification naming the VM, when
  Horda's window doesn't have the focus; and the bell rung while no Horda was attached, which tmux
  keeps as `#{window_bell_flag}` until an attach clears it, so Horda would read it just before.
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
