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
herdr-core keeps, and no others. The tabs also show what an agent does with it on every distribution,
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
connection is gone, as herdr-core runs in your login there. tmux needs no such step.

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

**Nobody has tried these steps with a real phone yet,** only with a program that logs in as Herdr Mobile
does. The app itself was tried on an iPhone, by another way into the VM, and worked. If you try them, tell us how it went, in an
[issue](https://github.com/mvysny/horda/issues).

The phone logs in to each VM by ssh, and starts herdr-core there. The VM has no address of its own on
your network, so its host passes a port on to it: port 2201 to the VM `web`, say, and 2202 to `phone`.
The host sees only what ssh encrypted, and the phone gets no login on the host. You choose the ports.

The phone has to reach the host: in the same network, or through a VPN such as Tailscale, from anywhere.

### In the VM

- **Its ssh takes keys alone,** as whoever reaches the port may try to log in. Put
  `PasswordAuthentication no` into `/etc/ssh/sshd_config.d/10-keys.conf`, run `sudo systemctl reload
  sshd`, or `ssh` on Ubuntu, and `sudo sshd -T | grep -i passwordauth` has to say `no`.
- **The phone's key:** Herdr Mobile shows its public key; add it as a line to `~/.ssh/authorized_keys`.
- **What the phone will ask you:** the first time, it shows the fingerprint of the key of what it
  reached. It has to be the VM's, not the host's. This prints it:

  ```
  ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
  ```

  A VM that was installed anew has another, and the phone warns of it.

### On its host

**The VM needs an address that stays.** With libvirt's own network, give it one by its MAC address, which
`virsh -c qemu:///system domiflist web` prints; it has it from its next start on:

```
virsh -c qemu:///system net-update default add ip-dhcp-host \
  "<host mac='52:54:00:12:34:56' name='web' ip='192.168.122.50'/>" --live --config
```

**The port,** in two files, by systemd. Name them after the VM, and the host can tell you later which port
is whose. `/etc/systemd/system/phone-to-web.socket`:

```
[Unit]
Description=A port for a phone to the VM web

[Socket]
ListenStream=2201

[Install]
WantedBy=sockets.target
```

and `/etc/systemd/system/phone-to-web.service`, with the VM's address:

```
[Unit]
Description=What passes the port on to the VM web
Requires=phone-to-web.socket

[Service]
ExecStart=/usr/lib/systemd/systemd-socket-proxyd 192.168.122.50:22
```

With SELinux, as on Fedora, allow it once for all VMs:

```
sudo setsebool -P systemd_socket_proxyd_bind_any=on systemd_socket_proxyd_connect_any=on
```

Then start it, now and at each boot:

```
sudo systemctl daemon-reload
sudo systemctl enable --now phone-to-web.socket
```

If a firewall runs on the host, let the port in; on Fedora, `sudo firewall-cmd --permanent
--add-port=2201/tcp` and `sudo firewall-cmd --reload`. To listen on Tailscale's address alone, write that
before the port, `ListenStream=100.64.0.7:2201`, and `FreeBind=yes` under it.

**Which port is whose:**

```
systemctl list-sockets 'phone-to-*'
```

With Tailscale on the host, `sudo tailscale serve --bg --tcp 2201 tcp://192.168.122.50:22` should do
without the two files and the firewall, and `tailscale serve status` lists the ports. Its documentation
says so; we haven't tried it.

### In Herdr Mobile

Add a machine for each VM: the host's address, the VM's port, and your user in the VM. Its terminals are
those of Horda's tabs.

- **The phone and Horda share a terminal's size,** that of whoever typed or opened it last: while the
  phone shows one, it is small in Horda. It is as wide as before once you type in Horda.
- **"New space" hides your other terminals from Spaces:** from then on, the app shows there only what was
  put into a space on the phone. The others run on, stay in Horda, and are in the Inbox when they need you.
- **It sends no notifications yet:** you have to look.
- **If a machine shows as offline on Android** though the port works, it may be
  [herdr#6514](https://github.com/herdrdev/herdr/issues/6514).
- **On an iPhone, a second VM may be refused,** as it is at the same address:
  [herdr-app#886](https://github.com/herdrdev/herdr-app/issues/886).
- Herdr Mobile is closed source, so give its key to nothing but VMs. For the iPhone, Hirte is another
  client, open source and small.
- While the VM is off, the phone waits in vain rather than being told so.

### If you lose the phone

Its key opens all of each VM that has it, not only the terminals. Take its line out of
`~/.ssh/authorized_keys` in each VM; until then, whoever unlocks the phone is in. The host and the VMs
without the key stay closed to it.
