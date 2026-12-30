---
title: Troubleshooting
nav_order: 11
---

# Troubleshooting

## Up to Horda 0.2, a toast at each start

The toast says that a page shares Horda's network namespace. So it is with every page up to Horda 0.2;
0.3 is built on a Chromium that gives each page a network of its own. The page sees none of your files,
and Chromium's own filters keep it off the network; what is missing is the barrier behind them.

## On Ubuntu, a host can't be added by its name

**On Ubuntu, add a host by its address, not its name,** such as `192.168.1.20`, or what `tailscale ip
-4` says on the host. By a name it fails, with `Temporary failure in name resolution`: in a Flatpak,
a rule of Ubuntu's AppArmor keeps `ssh-keyscan`, which asks a host for its key, from looking names
up: [Launchpad 2194257](https://bugs.launchpad.net/ubuntu/+source/apparmor/+bug/2194257). So it is on
26.04 and 26.10. `localhost` works, as Horda needs no lookup for it.

## On Ubuntu 26.10, Horda vanishes

**On Ubuntu 26.10, Horda may vanish as a code tab opens,** with `Fatal glibc error: getaddrinfo.c` in
the terminal it was started from. That is a bug of Ubuntu's kernel 7.3.0-23, of December 2026, which
ends Firefox and Thunderbird the same way:
[Launchpad 2193725](https://bugs.launchpad.net/ubuntu/+source/linux/+bug/2193725). Until Ubuntu fixes
it, start the kernel before it, 7.3.0-15, from GRUB's Advanced options, or turn IPv6 off for your
network connection.
