# Horda

Horda opens your projects as tabs of one window, whichever virtual machine they live in. It is for
working with AI coding agents safely: code, build tools and agents stay inside the VMs, so a rogue
build script or a misled agent can't reach the rest of your computer. Horda owns the window, the
list of projects and the connections; ssh, code-server and tmux do the rest.

**Today** it lists the projects of all your VMs and finds one by part of its name. Opening them as
tabs comes next, see `design/ideas/`.

## The setup it expects

**Your computer,** the host: Linux with GNOME, Python 3.11 or newer, and `ssh`. No development tools
and no agents; those live in the VMs.

**Each VM:**

- an ssh server that lets you in with a key, without asking for a password,
- your projects as git repositories under `~/work`, at most three folders deep,
- for what comes next: code-server, for reading and editing code, and tmux, so that agents and
  terminals survive a closed window.

How many VMs, and what goes into which, is up to you: one per customer, per kind of work, or per
project. The less a VM holds, the less an accident in it can cost.

## Install

On the host, from Fedora's own packages:

```
sudo dnf install python3-gobject gtk4 libadwaita openssh-clients
```

Get a checkout of this repository, and list your VMs in `~/.config/horda/config.toml`:

```toml
[[vm]]
name = "web"
ssh = "dev@web-vm"

[[vm]]
name = "phone"     # without ssh, the name is also the host to connect to
```

Anything from `~/.ssh/config` works as `ssh`. Then start it:

```
bin/horda
```

**Read an update before you run it.** Horda runs on the host and can reach every VM, so it is the one
program an attacker in a VM would like to change: `git fetch`, then
`git log -p HEAD..origin/master`, then `git merge`.

## Develop

```
sudo dnf install python3-pytest python3-mypy ruff mutter dbus-daemon
bin/check
```

`bin/check` runs the tests, the type checker, the linter and the doc checks; CI runs the same. The
tests need no VM and no screen: they open the real window on a headless GNOME compositor and press
real keys.
