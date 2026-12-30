---
title: Install
nav_order: 2
---

# Install

Horda is a Flatpak, for any distribution with GNOME on Wayland: one file with Qt, Chromium and the
rest inside, which sees none of your files but `~/Downloads`. Fedora Workstation has `flatpak`; on
Ubuntu, `sudo apt install flatpak curl` brings it, with `curl` for the download.

Download `horda.flatpak`, 120 MB, from [the newest release](https://github.com/mvysny/horda/releases/latest)
on GitHub, install it and start it:

```
curl -fLO https://github.com/mvysny/horda/releases/latest/download/horda.flatpak
flatpak install --user horda.flatpak
flatpak run io.github.mvysny.Horda
```

Before it installs, `flatpak` lists what Horda may reach on the client machine:
[What Horda may reach](#what-horda-may-reach) explains each word of it.

The install fetches KDE's runtime from Flathub, some 1.1 GB, unless you have it. Horda is then in
GNOME's app grid as **Horda**, and can be pinned to the dash. If it isn't there, log out and in again
once.

## Update

**Install each new release soon.** A code tab's page is the VM's to write, and Horda's own Chromium
draws it on the client machine, so Chromium's security fixes are part of what keeps the VM out. They
come with Horda's releases alone, weeks or more after Chrome's, and none installs itself. Once one is
out, quit Horda and run the same three commands: the new Horda replaces the old one and keeps its state.
`flatpak update` updates the runtime, not Horda.

From 0.3 on, Horda says at the bottom of Projects that a newer release is out, with a button that opens
its page. For that it asks GitHub at each start and once a day which release is the newest, and GitHub
sees your IP address; it downloads nothing. **Look for newer releases of Horda** in the preferences turns
it off. Horda 0.1 and 0.2 don't say it: on GitHub, choose Watch, Custom, Releases.

What each release brings is in the [changelog](https://github.com/mvysny/horda/blob/master/CHANGELOG.md).

**Read an update before you run it,** or have an agent read it. Horda runs on the client machine and
can reach every VM, so it is the one program an attacker in a VM would like to change. A release is a
tag, so in a clone of [Horda's repository](https://github.com/mvysny/horda) `git log -p 0.1..0.2` is all that
changed in Horda between those two.

## Check the file

From 0.2 on, GitHub lets nobody change a release's files or its tag once it is out, and signs what
they were. With [gh](https://cli.github.com/), logged in, this says whether yours is the newest
release's:

```
gh release verify-asset horda.flatpak -R mvysny/horda
```

It doesn't say that the file was built from the tag's source: it is built on the maintainer's
computer. To be sure of that, build it yourself, see [DEVELOPING.md](https://github.com/mvysny/horda/blob/master/DEVELOPING.md#build-the-flatpak).

## Your files, and Horda's own

Of your files, Horda sees `~/Downloads`, which is where Files copies to and from. To give it
another folder too, such as `~/music`:

```
flatpak override --user --filesystem=~/music io.github.mvysny.Horda
```

There is no config file. Horda remembers the hosts you add, the port on the client machine and the
colour it gave each VM, the port at which it paired a VM's Orca, how far the pages are zoomed, the
terminals' theme and font, the folder of the client machine that Files showed last, and the folders
you opened last, in `state.json` in `~/.var/app/io.github.mvysny.Horda/.local/state/horda/`. Beside
it are Horda's own key, `id_ed25519`, and the keys of the hosts that you accepted, `known_hosts`.
Horda's key has no passphrase, so whoever reads that folder gets into all of your VMs. To end that,
[take the key out of each host's list](https://mvysny.github.io/horda-gateway/administer/#shut-a-client-out).
Which user a VM is logged in to is up to [the Gateway's settings](https://mvysny.github.io/horda-gateway/administer/#settings)
on its host.

## What Horda may reach

A Flatpak runs in a sandbox: it reaches nothing of the client machine but what it names, and
`flatpak` shows you those names before you say yes. For Horda it prints this:

```
io.github.mvysny.Horda permissions:
    network      wayland      dri      file access [1]      dbus access [2]      system dbus access [3]

    [1] xdg-download
    [2] org.freedesktop.Notifications
    [3] org.freedesktop.login1
```

The numbers only point to the lines below them. Horda needs each of them:

| It says | What that is | What Horda does with it |
|---|---|---|
| `network` | your network and the internet | reaches your hosts over ssh, and through them the VMs. From 0.3 on, asks GitHub for the newest release, unless you turn that off. Flatpak can't allow only some addresses, so this is all of the network, with the servers on the client machine |
| `wayland` | the way to show a window | shows its window. It can't see your other windows or type into them |
| `dri` | the graphics card | draws code-server's pages with it, which is faster; not your camera or other devices |
| `xdg-download` | your `~/Downloads`, to read and to write | Files copies to and from there |
| `org.freedesktop.Notifications` | your desktop's notifications | tells you that a terminal rang its bell, as when Claude Code waits for you, or that a copy in Files does |
| `org.freedesktop.login1` | the system's service for logins, suspend and shutdown | hears that the client machine woke up, and then checks its connections at once. The permission would let it ask for a suspend or a shutdown too; Horda never does |

Horda 0.1 lists four more, `xdg-config/kdeglobals:ro`, `com.canonical.AppMenu.Registrar`,
`org.kde.KGlobalSettings` and `org.kde.kconfig.notify`. They are for KDE's colours, fonts and menu bar,
and came with KDE's runtime, the libraries that Horda is built on; Horda never used them, and later
versions refuse them.

`dbus` is how programs on Linux talk to each other: `dbus access` is to those of your desktop, and
`system dbus access` to those of the system. Horda may talk to the ones named and, as every Flatpak
may, ask the desktop to do a thing for it, which is how a link opens in your browser.

**What isn't in the list, Horda can't reach:** the rest of your files, `~/.ssh` and ssh's agent among
them, your microphone and camera, and the programs on the client machine, which it can't start. What
it does reach is your VMs, as that is what it is for.

The last lines are about the install itself: `stable` is the version's branch, `i` means install,
`horda-origin` is the name that Flatpak gives to where the app came from, here your file, and the
download is 0 bytes as you have that file already.
