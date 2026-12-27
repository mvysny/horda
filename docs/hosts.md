---
title: Hosts
nav_order: 3
---

# Hosts

A host, or VM host, is a machine that has VMs. The *client machine* is the one that Horda runs on,
the one you sit at. The hosts, the VMs and the client machine all run Linux; there is no support for
macOS or Windows.

## The client machine

It needs GNOME on Wayland, and Flatpak. No development tools and no agents; those live in the VMs.

## What a host needs

The client machine is a host too if it has VMs: the host `localhost`. Each host needs:

- [Horda's Gateway](https://mvysny.github.io/horda-gateway/), a script that is all that Horda
  reaches there. Its manual says what it protects, who then has access, and
  [how to set it up](https://mvysny.github.io/horda-gateway/setup/) and try it before Horda is there;
- a network where no VM can pose as another. On libvirt's default one, a VM with root can take
  another VM's address, and with it that VM's tabs, so the Gateway refuses the VMs there and says
  why. Put libvirt's `clean-traffic` filter with a fixed IP on every VM of the network, as
  [virtui](https://github.com/mvysny/virtui)'s health check does, or allow such VMs in the Gateway's
  settings on the host. The filter lets only IPv4 and ARP through: no IPv6, and containers or nested
  VMs bridged inside the VM with MACs of their own lose their network. A VM keeps the address the
  filter gives it; another one set inside it is dropped. A VM bridged to your LAN is never safe from
  the LAN's other machines this way, and has to be allowed;
- virtui, running. It gives each VM the memory it needs and takes back what it doesn't; Horda starts
  and shuts down VMs, and leaves their memory to virtui.

## Add a host

Type its hostname at the bottom of Hosts, with a port after a colon if its sshd isn't at 22, such as
`localhost:8500` for the end of a tunnel. Horda shows the command that sets the Gateway up there,
with Horda's key in it, and the fingerprint of the key that the host answers with: compare that with
the one that the setup printed, or paste the printed one and Horda compares. From then on Horda
refuses a machine there that has another key. If you installed the host anew, forget it and add it
again.

Horda logs in with a key of its own. It reads neither `~/.ssh` nor ssh's agent, so what
`~/.ssh/config` says of a host, such as a jump host, doesn't count.

## Forget a host

Forget, in the `⋮` menu next to a host, only makes Horda forget it and its key: the host still lets
Horda in, until you [take Horda's key out of its
list](https://mvysny.github.io/horda-gateway/administer/#shut-a-client-out).