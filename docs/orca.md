---
title: Orca
nav_order: 8
---

# Orca

[Orca](https://github.com/stablyai/orca) is an IDE for agents, which can run in a VM as a server.
Horda shows its page in a tab and pairs it by itself.

**This is experimental:** it works with your version of Orca or it doesn't, and no more is planned
for it. Horda was tried with Orca 1.4.322.

## Install Orca

You install it: click Terminal in the VM's row, and run these there, with the newest version from
[its releases](https://github.com/stablyai/orca/releases) in place of 1.4.322. It needs `git` and
`curl`, 1.5 GB of the VM's disk and, doing nothing, about 1 GB of its memory. On Ubuntu:

```
curl -fLO https://github.com/stablyai/orca/releases/download/v1.4.322/orca-ide_1.4.322_amd64.deb
sudo apt install ./orca-ide_1.4.322_amd64.deb
```

On Fedora:

```
sudo dnf install https://github.com/stablyai/orca/releases/download/v1.4.322/orca-ide-1.4.322.x86_64.rpm
```

Then on both, so that it runs from now on, also after the VM starts again:

```
loginctl enable-linger
orca-ide serve service install --port 6768 --bind 127.0.0.1
```

Back in Projects, the VM's row has an Orca button. `127.0.0.1` keeps other machines out, as Orca
listens to all of them otherwise; a toast says so then. Orca's server for Linux alone, a tarball,
won't do: it comes without the page. If you sign in to Orca's cloud there, phones can reach the VM
through it, past the Gateway.

## Use Orca

Orca opens from the Orca button in a VM's row, if the VM has it: one tab for each VM, in the VM's
own group, with all of the VM's projects. The first time, Horda pairs the page with Orca. If Orca
doesn't let it in any more, as after `orca-ide pair revoke`, R in the action menu of its tab, Pair
Orca Again, does it anew. Its terminals and agents are Orca's own: Horda shows no bell of theirs.
After a start of Horda, open it again with the button.

## Update Orca

Run `systemctl --user stop orca-serve`, install the newer package as above, and `systemctl --user
start orca-serve`.