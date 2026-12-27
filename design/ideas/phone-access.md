# Horda opens a port for a phone

**Waits on `horda-herdr.md`,** which would take its place (2026-12-27).

The owner's decision, 2026-12-26, in place of "the ports are the manual's": Horda itself leads a port of
the client machine to a VM's sshd, so that Herdr Mobile reaches the VM's herdr-core without anything
set up on the host. After the terminals on herdr-core, in a PR of its own. Not tried yet.

```
phone ──Wi-Fi or a VPN──▶ the client machine:PORT ──Horda, the Gateway's `port`──▶ web's sshd ──▶ hc, in web
```

- **herdr-core listens on no port** (`R_herdr_core`): the phone logs in with ssh, so the port goes to the
  VM's sshd. Horda leads ports into VMs already, `Way.dig`, by the Gateway's `port`, so the Gateway needs no
  change, the host no unit, no SELinux boolean, and the VM no address that stays.
- **"Phone access", a switch for each VM, off until the user turns it on,** with a port that stays the same,
  as code-server's does.
- **It listens on one address that the user picks,** such as Tailscale's or the Wi-Fi's, never on all: else
  a laptop opens its VMs' sshds to every network that it joins. What passes is ssh's, but whoever reaches
  the port may try to log in, so the VM's sshd should take keys alone.
- **Once on, Horda shows** the address and the port, the fingerprint of the VM's own key, asked in the VM,
  and that the phone's key goes into the VM's `~/.ssh/authorized_keys` first, which stays the user's to do.
- **Only while Horda runs and the client machine is awake;** the owner is fine with that. A port of
  the host's own, `R_port_to_vm`, works without either, and stays in the manual for whoever wants
  that.
- The phone has to reach the client machine: on the same network, or through a VPN on both, such as
  Tailscale, logged in, with no `tailscale serve`.

## Open

- To which address may Horda bind in the Flatpak, and what does Fedora's or Ubuntu's firewall let through?
- What does it do when the picked address is gone, as after leaving the Wi-Fi, and when it is back?
- Where the switch is: the VM's row in Projects has its buttons already.
- Herdr Mobile's bugs in `docs/herdr.md`: iOS may refuse a second VM at another port of one address.
