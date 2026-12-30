---
title: Home
nav_order: 1
permalink: /
---

<img src="assets/icon.svg" alt="Horda's icon: a horde of agents, each peeking out of a crate of its own" width="128">

# Horda

Horda is for programming in safe environments, above all with AI coding agents: code, build tools and
agents stay inside virtual machines, so a rogue build script or a misled agent can't reach anything
else. It opens your projects as tabs of one window, whichever VM they live in: VS Code in the form of
code-server, terminals with your agents, and the VM's files.

It isn't yet another agentic IDE, and it doesn't manage your VMs:
[why there is a Horda](https://github.com/mvysny/horda#why-yet-another-agentic-ide), and
[how it compares to other tools](compared.md).

## Start here

1. [Install](install.md) Horda, a Flatpak, on the *client machine*, the one you sit at.
2. Set up each [host](hosts.md), a machine that has VMs, and add it in Horda. The client machine can
   be one too.
3. Set up each [VM](vms.md): ssh, code-server and tmux.
4. Type the name of a project's folder, and press Enter. [Using Horda](use.md) has the rest.

## The parts, and their manuals

| Part | Where it runs | What it does | You need it |
|---|---|---|---|
| **Horda** | the client machine | the window with your projects; this manual | yes |
| **[Horda's Gateway](https://mvysny.github.io/horda-gateway/)** | each host | the one way to the host's VMs, which keeps Horda off the host itself | yes |
| **[horda-herdr](https://mvysny.github.io/horda-herdr/)** | a host | shows the terminals of all its VMs on your phone; a prototype | no |

The Gateway and horda-herdr are projects of their own. Their manuals have their setup, their settings
and what they protect; this one says where you need them.

## All pages

| Page | What is in it |
|---|---|
| [Install](install.md) | the Flatpak, updating and checking it, what Horda may reach on the client machine, where it keeps its files |
| [Hosts](hosts.md) | what a machine with VMs needs, adding one |
| [VMs](vms.md) | what a VM needs, code-server's settings |
| [Using Horda](use.md) | finding a folder, the tabs, the terminals, links, preferences |
| [Worktrees](worktrees.md) | an agent on a branch of its own |
| [Files](files.md) | copying between a VM and the client machine |
| [Orca](orca.md) | Orca in a VM, and its page in a tab; experimental |
| [herdr-core](herdr.md) | herdr-core instead of tmux, and your agents on your phone |
| [Keys](keys.md) | all of Horda's keys |
| [Troubleshooting](troubleshooting.md) | Ubuntu's bugs, the toast at each start up to 0.2 |
| [Compared to other tools](compared.md) | agent apps, sandboxes for agents, VS Code with Remote - SSH |
