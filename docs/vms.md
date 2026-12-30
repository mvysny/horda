---
title: VMs
nav_order: 4
---

# VMs

Each VM needs:

- an ssh server that lets its host in: `./authorize-vms` of the Gateway
  [puts the host's key there](https://mvysny.github.io/horda-gateway/setup/#2-let-the-gateway-into-the-vms),
  or put the key that the Gateway's setup printed into your user's `~/.ssh/authorized_keys` there by
  hand. Only the host has to reach the VM. The VM's own key isn't checked,
  so a VM installed anew connects once it has the host's key again,
- [code-server](https://github.com/coder/code-server), running as a service of the user that the
  host logs in as, with [the settings below](#code-servers-settings),
- `tmux`, which every terminal runs in; from 3.9 on, the tabs show what an agent does. Or
  [herdr-core](herdr.md), from Horda 0.2 on, if you want the terminals on your phone,
- `curl`, which tells code-server to open a file whose path you click in a terminal; most systems
  have it,
- if you want their tabs, [lazygit](https://github.com/jesseduffield/lazygit) and
  [Claude Code](https://claude.com/claude-code), where the login shell finds them; and `git`, for
  the worktrees,
- [Orca](orca.md), if you want to try it: its tab is experimental.

A VM doesn't need fzf: it only lists its folders, and Horda searches the lists of all VMs at once.

## code-server's settings

code-server's settings are in `~/.config/code-server/config.yaml` in the VM, which code-server
writes as it first starts. Horda reads the address and the password there and logs you in. Change
only the port, from 8080 to another such as 5000: many web apps want 8080 too, and whichever comes
second doesn't start. Then restart code-server, which ends what runs in its own terminals, but not
in Horda's:

```
sudo systemctl restart code-server@$USER
```

Leave the rest as code-server wrote it:

- `127.0.0.1`: no other VM and nothing on your network reaches code-server. Horda does, as the
  host's ssh ends inside the VM.
- `auth: password`: other users of the client machine can reach the forwarded port too.
- `password`: a random one, so another in each VM but a clone. A VM that was taken over knows its
  own, and the same one could let it into the others: the forwarded ports of all VMs meet on the
  client machine, where the page of one VM can send a password to the login page of another.
- `cert: false`: ssh encrypts already, and Horda refuses any other value.

A toast says so if the port is 8080, or if other machines may reach the address.

## How many VMs

How many VMs, and what goes into which, is up to you: one per customer, per kind of work, or per
project. The less a VM holds, the less an accident in it can cost.
