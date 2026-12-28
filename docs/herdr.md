---
title: herdr-core
nav_order: 9
---

# herdr-core instead of tmux

*From Horda 0.2 on.*

Horda's terminals live in the VM and outlive a lost connection and Horda's own end. What keeps them
there is tmux, or, if you pick it, [herdr-core](https://github.com/herdrdev/herdr-core), `hc` for
short. It is one choice for all of Horda and all VMs.

Pick herdr-core if you want your agents on your phone: its app, Herdr Mobile, shows the terminals that
herdr-core keeps, and no others, [those of all your VMs](#your-agents-on-your-phone). The tabs also show what an agent does with it on every distribution,
where tmux can do so only from 3.9 on. **If you want neither, stay with tmux:** your distribution
packages and updates it, which it doesn't for herdr-core.

What is different in Horda:

- The mouse selects without Shift, and a click on a web address or a path still takes it. While text
  is selected, the pointer is no hand over a path; the click works.
- A bell that rings while Horda is closed is lost. What an agent says it does isn't.
- Ctrl+^ does nothing: herdr-core keeps one key for itself, and Horda takes the one that the fewest
  programs use.
- A terminal scrolls back as far as herdr-core's 5 MB for each go: some 3,000 lines in a wide window.
  `history_mb` in `~/.config/herdr-core/config.toml` in the VM changes that.

## Install herdr-core in each VM

You install it, as you do tmux. Click Terminal in the VM's row and run these there. They install one
program, 0.1.23, which this Horda was tried with, and check that it is the one that was tried:

```
curl -fLO https://releases.herdr.dev/core/0.1.23/herdr-core-linux-x86_64.tar.gz
echo "c2779a183d8dae5183e08a3492b7fcb24e95d5da26386428365a884a9c02066d  herdr-core-linux-x86_64.tar.gz" | sha256sum -c
tar -xzf herdr-core-linux-x86_64.tar.gz herdr-core
mkdir -p ~/.local/bin
install herdr-core ~/.local/bin/
ln -sf herdr-core ~/.local/bin/hc
```

`sha256sum` has to say `OK`; if it doesn't, stop there. On ARM, the file is
`herdr-core-linux-aarch64.tar.gz`, and its sum
`7ea2d4a3ed1d5b8b93331f72666aabf6e219dc73c1791a84ab4ff4a6ef93483d`.

Then let your programs in the VM run on without a login:

```
sudo loginctl enable-linger $USER
```

**Without that, closing Horda ends every terminal in the VM** within some minutes, once its last
connection is gone, as herdr-core runs in your login there. A toast says so as you open a terminal in
such a VM. tmux needs no such step.

A newer version comes from the same place, or by `hc update`, and the terminals run on meanwhile. The
sums are on the same server as the files, and nobody signs them: so wait a couple of weeks with a new
one, for others to find what is wrong with it.

## Switch Horda to it

1. Close every terminal tab, lazygit's and Claude Code's too, which ends what runs in them.
2. In the preferences, under General, pick herdr-core at "Keep terminals with". While a terminal tab is
   open, it is greyed out.

Horda now lists what herdr-core has in each VM, and makes its new terminals there. What tmux still had
runs on, out of sight, and is back once you pick tmux again. In a VM without herdr-core, a terminal's
tab says so.

## Your agents on your phone

[horda-herdr](https://mvysny.github.io/horda-herdr/) on a VM host shows Herdr Mobile the terminals of
all VMs there, with one key and one address, also while the client machine sleeps. It reaches the VMs
through the same Gateway as Horda does; neither needs the other. It is a prototype: its manual says
what was tried, what it protects, and [how to set it
up](https://mvysny.github.io/horda-herdr/setup/). You have done its first two steps already,
herdr-core in each VM and the Gateway.

With it and Horda switched to herdr-core, both have the same terminals:

- **Horda's tabs are on the phone,** in a space for each of Horda's groups: `shop (web)` has the
  terminals of the project `shop` in the VM `web`, its lazygit and Claude Code too.
- **A terminal that you start on the phone gets a tab in Horda** once you come back to Horda's window
  from another, or show Projects.
- **Ending one on either side ends it for both.**
- **The phone and Horda share a terminal's size,** that of whoever typed or opened it last: while the
  phone shows one, it is small in Horda. It is as wide as before once you type in Horda.
