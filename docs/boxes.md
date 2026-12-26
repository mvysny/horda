---
title: Boxes
nav_order: 3
---

# Boxes

A box is a machine that has VMs. The boxes, the VMs and your computer all run Linux; there is no
support for macOS or Windows.

## Your computer

The host, where Horda runs, needs GNOME on Wayland, and Flatpak. No development tools and no agents;
those live in the VMs.

## What a box needs

Your computer is a box too if it has VMs: the box `localhost`. Each box needs:

- [Horda's Gateway](https://github.com/mvysny/horda-gateway), a script that is all that Horda
  reaches there. Its README says what it needs, how to set it up and who then has access;
- a network where no VM can pose as another. On libvirt's default one, a VM with root can take
  another VM's address, and with it that VM's tabs, so the Gateway refuses the VMs there and says
  why. Put libvirt's `clean-traffic` filter with a fixed IP on every VM of the network, as
  [virtui](https://github.com/mvysny/virtui)'s health check does, or allow such VMs in the Gateway's
  settings on the box. The filter lets only IPv4 and ARP through: no IPv6, and containers or nested
  VMs bridged inside the VM with MACs of their own lose their network. A VM keeps the address the
  filter gives it; another one set inside it is dropped. A VM bridged to your LAN is never safe from
  the LAN's other machines this way, and has to be allowed;
- virtui, running. It gives each VM the memory it needs and takes back what it doesn't; Horda starts
  and shuts down VMs, and leaves their memory to virtui.

## Add a box

Type its hostname at the bottom of Boxes, with a port after a colon if its sshd isn't at 22, such as
`localhost:8500` for the end of a tunnel. Horda shows the command that sets the Gateway up there,
with Horda's key in it, and the fingerprint of the key that the box answers with: compare that with
the one that the setup printed, or paste the printed one and Horda compares. From then on Horda
refuses a machine there that has another key. If you installed the box anew, forget it and add it
again.

Horda logs in with a key of its own. It reads neither `~/.ssh` nor ssh's agent, so what
`~/.ssh/config` says of a box, such as a jump host, doesn't count.

## Forget a box

Forget, in the `⋮` menu next to a box, only makes Horda forget it and its key: the box still lets
Horda in, until you take Horda's key out of its list.