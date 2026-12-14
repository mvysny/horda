# Terminal tabs, and what they make possible

Alt+T opens a terminal tab today: `ssh -t` into the VM, a login shell in the home folder, ended with
the tab. Next:

- **In the tab's folder.** The path comes from the VM, so it can't go into the command as it is: a
  folder named `$(…)` would run. Sent as base64, in which no shell reads anything, and decoded in the
  VM: `sh -c 'cd "$HOME/$(echo d29yay9zaG9w | base64 -d)"; exec "$SHELL" -l'`. Needs a `D_` entry,
  as it bends the invariant that what comes from a VM never becomes part of a command.
- **Following the shell's `cd`** when a terminal opens from a terminal: VTE keeps the folder the
  shell reports (OSC 7), but bash reports it over ssh only if the VM is set up to, and the path is
  the VM's word, so it would go over as base64 too.
- **Surviving a closed tab:** a tmux session per project, so closing the tab, or Horda, only cuts the
  connection and the agent works on.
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
