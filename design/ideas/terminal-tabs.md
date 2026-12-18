# Terminal tabs, and what they make possible

Alt+T and then T open a terminal tab today: a tmux session in the VM, its login shell in the folder of the tab
it was opened from, or where that terminal's shell is; every session is a tab once Horda starts.
Next:

- **Code tabs back after a restart**, as the terminals are. They have no session in the VM to find,
  so they would come from the saved state.
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
