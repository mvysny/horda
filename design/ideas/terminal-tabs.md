# Terminal tabs, and what they make possible

After `code-server-tabs.md`.

- **A terminal tab** runs `ssh` into a tmux session per project, so closing the tab, or Horda, only
  cuts the connection and the agent works on. Needs `vte291-gtk4`, packaged in Fedora.
- **A mark for "this agent is done or waiting":** the agent rings the terminal bell, Horda marks the
  tab and shows a notification naming the VM. *Untested,* above all whether tmux passes it on.
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.
- **Reviewing a diff:** lazygit in a terminal tab, or a review tool in the VM shown as a web tab. Not a
  viewer of our own: Horda never looks inside its tabs.
- **A leader key** for the rare actions, with a small popup that lists the keys.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
