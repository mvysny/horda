<img src="horda/ui/icon.svg" alt="Horda's icon: a horde of agents, each peeking out of a crate of its own" width="128">

# Horda

Horda is for programming in safe environments, above all with AI coding agents: code, build tools
and agents stay inside virtual machines, so a rogue build script or a misled agent can't reach
anything else. It opens your projects as tabs of one window, whichever VM they live in. A
tab shows a VM's code-server, a terminal or the VM's files, and every connection into a VM is ssh.
Horda owns the window, the list of projects and the connections; ssh, code-server and tmux do the
rest.

**Today** it shows your VMs and how busy the machines are that run them, starts a VM and shuts it
down, finds a folder in any running VM as you type, and opens it in that VM's code-server, in a
tab; a terminal in the same VM and folder goes next to it, in a tmux session that outlives a lost
connection and the window, and is a tab again when Horda starts. The folders you opened last come
first, also those in a VM that is off.

From 0.2 on, [herdr-core](https://mvysny.github.io/horda/herdr/) can keep the terminals in place of tmux. Then
your phone has them too: [horda-herdr](https://mvysny.github.io/horda-herdr/) shows Herdr Mobile the
terminals of all VMs of a host.

The window is Qt 6, and code-server's pages are drawn by Qt WebEngine, which is Chromium, the engine
VS Code is made for. The terminals are drawn by qtermwidget, LXQt's terminal widget. The preferences
pick their font, and their colours among alacritty-theme's themes.

## Why yet another agentic IDE?

Horda isn't one. It has no editor, no agent chat and no diff viewer: the IDE is the code-server in
each VM, with the extensions installed there, the agents run in tmux there, and Horda puts them side
by side in one window. What it adds is what is around them: the VMs of all your hosts in one list,
buttons that start and shut down each one, a search for a folder in all of them at once, and a
client machine that none of them can reach. It is Python, installed as its source, and an update is a
diff that you, or an agent of yours, can read before you run it.

Nor does it manage VMs. You create them, with whatever tool you like; Horda starts them, shuts them
down, and installs nothing of its own in them.

[Compared to other tools](https://mvysny.github.io/horda/compared/) says what the agent apps, the
sandboxes for agents and VS Code with Remote - SSH do instead.

## Install

Horda is a Flatpak, for any distribution with GNOME on Wayland:

```
curl -fLO https://github.com/mvysny/horda/releases/latest/download/horda.flatpak
flatpak install --user horda.flatpak
flatpak run io.github.mvysny.Horda
```

It needs VMs that are set up for it, on the *client machine*, the computer that Horda runs on, or on
others. Nothing tells you of a new release, and Chromium's security fixes come with those alone, so
read [Update](https://mvysny.github.io/horda/install/#update) too.

## The manual

It is at **https://mvysny.github.io/horda/**: how to [install](https://mvysny.github.io/horda/install/) and update Horda, what
your [hosts](https://mvysny.github.io/horda/hosts/) and [VMs](https://mvysny.github.io/horda/vms/)
need, [how to use it](https://mvysny.github.io/horda/use/), all its
[keys](https://mvysny.github.io/horda/keys/), and [what to do about the bugs of
others](https://mvysny.github.io/horda/troubleshooting/).

## Develop

[DEVELOPING.md](DEVELOPING.md) says how to run Horda from its checkout, test it and build the
Flatpak.

## License

MIT, see `LICENSE`. The terminal themes in `horda/alacritty-themes/` are alacritty-theme's, under
the Apache License 2.0 in the `LICENSE` beside them.
