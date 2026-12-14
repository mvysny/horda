# Terminal tabs, and what they make possible

Alt+T opens a terminal tab today: `ssh -t` into the VM, a login shell in the folder of the tab it was
opened from, or where that terminal's shell is, ended with the tab. Next:

- **Surviving a closed tab:** a tmux session per project, so closing the tab, or Horda, only cuts the
  connection and the agent works on. tmux's `#{pane_current_path}` would then say where a shell is,
  in place of the search for its mark.
- **A mark for "this agent is done or waiting":** the agent rings the terminal bell, Horda marks the
  tab and shows a notification naming the VM. *Untested,* above all whether tmux passes it on.
- **Files:** a key that starts a file manager on the host in the project's folder, over `sftp://`.
- **Reviewing a diff:** lazygit in a terminal tab, or a review tool in the VM shown as a web tab. Not a
  viewer of our own: Horda never looks inside its tabs.
- **A leader key** for the rare actions, with a small popup that lists the keys.
- `Q_terminal_key`: Alt+T takes bash's and fish's own Alt+T (transpose words) in a terminal tab.
  Ctrl+Shift+T is code-server's "reopen closed editor", Ctrl+Alt+T is Ubuntu's own terminal.

## Further out

- A VM, or a podman container, per project: the smallest blast radius. Horda would create them too.
