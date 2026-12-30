# A project's tabs run in a podman container in the VM

The projects of a VM share its home folder: a rogue build script in one reads the others, the keys
in `~/.ssh` and Claude Code's login. A container per project leaves it that project alone. So once a
project has a container, whatever Alt+T opens there runs in it: a terminal, Claude Code, lazygit,
and what those start. The owner's idea, 2026-12-30; before, it was a line about terminals only.

## Shape

- **The keeper stays in the VM,** tmux or herdr-core, and the session's program is `podman exec -it`
  into the container, where `horda.shell.create` has `$SHELL -l -c "exec claude"` today. The image
  needs neither tmux nor anything of Horda's.
- **The project's folder is mounted at the path it has in the VM,** so that the folder of a new
  terminal, a Shift+click on a path, Files and code-server mean the same file inside and outside. It
  is the main checkout's folder: that has the worktrees too, `.claude/worktrees/`, and the `.git`
  that they point to.
- **Horda enters the container and starts one that is stopped; the user makes it,** as with a VM
  (`D_purpose`). Preparing the environment, its JDK, tools and caches, is a `Containerfile` or a
  `devcontainer.json`, which podman and others build already.

Tried on 2026-12-30, rootless podman 6.2.1 with `--userns=keep-id` and Fedora 45's image, the folder
mounted at its own path, `HORDA_TAB` handed over with `podman exec -e`:

- The VM's `/proc` shows the marked processes in the container, and `cd -P /proc/PID/cwd` goes to
  the right folder, so `horda.shell.into` could find where a terminal's shell is as it does now.
- `podman exec` has no child processes, as what it starts belongs to the container. So
  `horda.shell.running` would find nothing, and closing a tab would end a working agent without
  asking. It has to look for the mark instead.
- A SIGHUP to `podman exec`, as when its session is killed, ended a shell and its `sleep` in the
  container too. A program that ignores the SIGHUP wasn't tried.

## Claude Code's login

It has to get in without a new login for each container. Whatever is handed over, all code in the
container can read, and Claude Code's docs warn of just that
(https://code.claude.com/docs/en/devcontainer).

- **A token of `claude setup-token`,** in `CLAUDE_CODE_OAUTH_TOKEN`, kept as a podman secret: the
  best so far. It lasts a year and is apart from the VM's own login; Remote Control and claude.ai's
  connectors don't work with it (https://code.claude.com/docs/en/authentication).
- **A volume at `~/.claude`,** with `CLAUDE_CONFIG_DIR` naming it, and one login in it: what the docs
  show. One volume for all containers lets one project change another's settings and hooks; one for
  each is a login for each.
- **The VM's `.credentials.json`, mounted or copied:** nothing to set up, but it is the VM's whole
  login. Whether a mounted file survives Claude Code renewing it, and a copy the VM's renewing its
  own, is to be tried.
- **The VM's whole `~/.claude`, writable: no.** Its settings hold hooks, commands that the VM's own
  Claude Code runs, so code in the container could write one and be out.

git's and the forge's tokens ask the same question: a token that can push only this repository.

## The ways out that stay

- **The project's folder is written inside and used outside.** code-server is in the VM, so its
  language servers and build tools run the project's build scripts there, as does its terminal; and a
  git hook written in the container runs with the next commit from the VM. Without an answer to
  `Q_ide` the container holds the agent, but not what it wrote.
- **The recipe is in the project's folder too,** if it is a `devcontainer.json`: an agent can add a
  mount of the home folder, and has it once the container is made again. So Horda never makes one
  anew from it unasked.
- **A build cache shared with the VM,** `~/.m2` or `~/.gradle`, is one more folder written inside and
  used outside.

## Open

- `Q_ide`: does code-server run in the container as well? Then each project has a server of its own,
  with a port and a password, where Horda expects one for each VM. Or does the IDE stay in the VM, with
  VS Code's restricted mode for the project?
- `Q_which`: how does Horda know a project's container? By what is mounted, a container with the
  project's folder at its own path, there is nothing to set up. A dev container has its folder at
  `/workspaces/` unless told otherwise. A label is the other way. Whatever podman says comes from the
  VM: Horda takes a container's id, checked to be hexadecimal, never its name.
- `Q_make`: is a page in the manual with a `Containerfile` to copy enough to prepare one, or does
  Horda offer to make the container, the first thing it would manage in a VM?
- `Q_mixed`: with a container there, how does the user still get a terminal in the VM itself, and how
  does a tab show which of the two it is in? A tab that silently opens in the VM would be the worst:
  if the container can't start, the tab has to say so.
- `Q_apps`: an app that listens in the container isn't at a port of the VM, where `D_app_ports` looks,
  unless the port was published when the container was made. `--network=host` would do it, and let the
  container reach all that listens in the VM.
- `Q_now`: `podman exec -it shop claude` typed into a terminal works today, with nothing of Horda's.
  Using it so for a while would show what is worth building.
