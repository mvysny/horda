# Horda takes any key a VM shows, and on request refuses one that another VM could pose as

Today ssh on each computer that runs Horda has to know each VM's key, accepted by hand once
(`D_strict_host_keys`): with two laptops, two acceptances per VM, and both again after a VM is
reinstalled. The check is there because the box's `ssh -W` dials an address, and on libvirt's
default network any VM with root can answer at another VM's address (`R_libvirt_spoofing`). Most
who run Horda want their agents and projects boxed in VMs, away from the host, and take that risk
between their VMs as it comes. Whoever doesn't puts libvirt's `clean-traffic` filter on every VM,
which keeps each to its own address, and Horda can see from the box whether every VM has it.

## The proposal

1. **ssh never checks a VM's key.** Each connection to a VM runs ssh with
   `StrictHostKeyChecking=no`, `/dev/null` for `UserKnownHostsFile` and `GlobalKnownHostsFile`, and
   `KnownHostsCommand=none`. No known key is consulted, so one that contradicts the VM's, in the
   user's files or from a command in their config, changes nothing: no "REMOTE HOST IDENTIFICATION
   HAS CHANGED" at each connection, into terminals too (`R_ssh_forward`), and a reinstalled VM just
   connects. No key is kept and none is accepted by hand, on any network.
2. **`locate` checks on the box whether the VM's network is clean,** whatever the switch below
   says. Where it is, Horda dials the `IP` from the VM's filter, not the one from its lease;
   elsewhere the lease's, as today.
3. **A switch, off by default, makes Horda refuse a VM whose network isn't clean.** It sits on a
   second page of the preferences, Advanced, as "Connect only to VMs that no other VM can pose as",
   with the subtitle "Needs libvirt's clean-traffic filter with a fixed IP on every VM of the box's
   network; virtui's health check adds it." On, Horda doesn't connect to such a VM, and the window
   says why: the ports of the bridge without the filter, without an `IP` or with the VM's `IP`, each
   named by its VM (`virsh domiflist`, run only then), or by itself where it is no VM's, such as the
   box's NIC on a bridge to the LAN. It points to virtui's health check, and to the switch.
4. **Off, the window says nothing about the network.** The switch's subtitle says what it is for; a
   warning at each connection would teach the user to look past it.
5. **virtui's health check adds the filter** ([virtui#8](https://github.com/mvysny/virtui/issues/8),
   done): a DHCP reservation in the network for the VM's MAC and address, and
   `<filterref filter='clean-traffic'><parameter name='IP' value='…'/>` in its interface, live and
   in its config.

The filter is worth having without Horda: the admin's own `ssh 192.168.122.5` on the box reaches
the right VM too. By address only: the names in dnsmasq's DNS still come from each VM's DHCP
request.

## What the switch off gives up

Where the network isn't clean, a VM with root can take another VM's address by gratuitous ARP and
answer the box's ssh in its place (`R_libvirt_spoofing`), and Horda connects to it. Root is no high
bar where agents work: a cloud image gives its user sudo without a password, and an agent let run
freely has it. The VM then gets `web`'s tab: what is typed there, and `web`'s browser session with
its code-server cookie (`D_code_server_password`), which logs in to `web`'s code-server wherever
that listens beyond loopback. The attack has to be aimed at Horda, though: it takes the address,
runs an sshd of its own and waits for the user to open `web`'s tab.

Today's hand acceptance refuses that VM's key, but only once `web`'s own was accepted, and only
until `web` is reinstalled: then the user accepts the new key, and few check it on the VM's own
screen first.

The host stays out of reach either way. Horda forwards nothing from the host into a VM, no ssh
agent, no port, no X11, so the VM posing as `web` gets a tab that shows what a VM sends, as any tab
does.

## The check, in `locate`, on the box

```
virsh dumpxml <uuid>                     # the VM's port, vnet<n>, and its bridge, virbr0
ls /sys/class/net/virbr0/brif/           # every port of the bridge
virsh nwfilter-binding-list              # each filtered port and its filter
virsh nwfilter-binding-dumpxml vnet<n>   # its IP, if given, and its owner's UUID
```

Clean means: every port of the bridge is in the list with `clean-traffic`, each binding has an
`IP`, and the VM's `IP` is in no other binding. The ports change only by what the box's admin does,
starting a VM or changing its filter, never by what a VM does; so a check at each connection holds,
unlike the detection set aside below. A connection made while the network was clean stays with the
VM it reached: whoever takes the address later can't take over ssh's session. A bridge to the LAN
has the physical NIC among its ports, without a filter, so a bridged VM is never clean; nor is a
bridge that a VM of somebody's own libvirt session joined through qemu-bridge-helper.

Each condition comes from what the test VMs did (`R_libvirt_spoofing`):

- **Every port, not the VM's:** the filter on `phone` is what keeps `phone` off `web`'s address.
- **An `IP` given:** without one, the filter allows the first address the VM sends from after it
  starts, even one that another VM's filter has. A `phone` started with `web`'s address got it,
  `web`'s filter pinned to it notwithstanding.
- **No duplicates:** libvirt takes the same `IP` on two ports.
- **The address from the filter, not the lease:** `clean-traffic` doesn't look inside a DHCP
  request, so a lease under `web`'s MAC may be `phone`'s doing (unverified). virtui's reservation
  has dnsmasq give `web`'s MAC only `web`'s address, but Horda would have to read the network's
  config to know that, and it is the filter that holds the VM to the address.

## What the filter costs a VM

For the switch's subtitle and virtui's advice:

- Only IPv4 and ARP pass: no IPv6, and containers or nested VMs bridged inside the VM with MACs of
  their own lose their network.
- The VM keeps its address; another one set inside it is dropped.
- A VM can still answer another's DHCP request and hand it an address that its filter drops: it can
  take `web` off the network, but not pose as it.

## Set aside

- **Hand acceptance where the network isn't clean** (this file's former proposal). ssh would check
  the key under `web.tower` and refuse an unknown or changed one, and the window would say how to
  check it on the VM's own screen and accept it into `~/.ssh/known_hosts.horda`. That keeps the two
  acceptances per VM with two laptops, again after each reinstall, and the advice for a stale key;
  and a network that stops being clean brings the check back against a key accepted before a
  reinstall, which the user then removes by hand. All of it for the takeover above, which hand
  acceptance catches only until the next reinstall, and which the switch stops for whoever wants it
  stopped.
- **Detect the takeover from the box's ARP table and bridge.** The address's MAC, that MAC's port
  and each VM's port do show who answers. But it is a sample, not a lock: a `phone` that knows the
  check takes the address after it, and the page's first request carries the cookie before an alarm
  could.
- **The box hands over the VM's key from its guest agent** (this file's first proposal). It works
  on any network with no admin, but Fedora's SELinux refuses the read (`R_qemu_ga_files`), each boot
  taints the VM, a `locate` takes nine more `virsh` calls, Horda keeps a known_hosts file of its own,
  and it protects only Horda, not the admin's own ssh.
- **vsock instead of the address:** the box would reach the VM by its CID, which only that VM
  answers. Each VM would need a vsock device, an sshd on vsock (systemd 256 sets one up by itself, as
  I recall) and socat on the box. Not tried.

## Open

- **One switch, or one per box.** A VM bridged to the LAN is never clean, so with the switch on it
  can't be reached at all, and whoever has one turns the switch off for every box. Per box, the
  switch would go with the box rather than in the preferences. It waits for somebody to need it.
- **The switch turned on while a tab of a VM that isn't clean is open:** its connection stays until
  it drops and the next one is refused, or Horda closes the tab at once.

## Trying it on the test VMs

What the checks behind `R_libvirt_spoofing` took, for when the build wants them again. `bin/vms`
puts both VMs on `default`, with this computer as their box.

- Announcing an address: Ubuntu's image has no `arping`, so a few lines of Python send the
  gratuitous ARP from a raw socket (`AF_PACKET`, as root). Run it in the foreground of
  `bin/vms ssh`: in the background it dies with the session.
- Which VM answers: `ssh <address> hostname` from the box, with `/dev/null` for the known_hosts
  files, beside `ip neigh show <address> dev virbr0`.
- A new port without a restart: `virsh attach-device --live` a NIC with a fixed MAC. In Ubuntu,
  first a `.network` with `Unmanaged=yes` for that MAC, or networkd takes the NIC by DHCP, through
  dracut's `zzzz-dracut-default.network`, before you can. `virsh detach-interface --mac` removes
  it; `detach-device` with the same XML finds two matches.
- A restart whose first packet comes from another address: Ubuntu's initramfs takes a lease first,
  so rebuild it without networking (`omit_dracutmodules+=" systemd-networkd network
  systemd-network-management dyn-netconf net-lib "`, then `dracut -f`), and give the address in a
  `.network` under `/etc/systemd/network/` that sorts before netplan's. The VM then has no address
  to ssh to; `virsh qemu-agent-command` with `guest-exec` still reaches it.
- Logins right after such a boot are refused, and sshd then shuts the box out for a while
  (`R_sshd_boot`): wait for the boot to end.
- `bin/vms reset` reverts the VMs' definitions too: a filter added with `--config` was gone after
  it.

## Until then

ssh checks each VM's key. The name Horda keeps it under, `web.tower`, doesn't change with the
address, so the lines for `*.tower` in `~/.ssh/known_hosts` can be copied to another computer as
they are; in a hashed file, `ssh-keygen -F web.tower` finds them.

## When it graduates

- The invariant "Horda never accepts an ssh key" becomes: "**ssh checks a box's key, never a
  VM's.** Where a VM's network isn't clean another VM can answer in its place, unless the Advanced
  switch refuses it. See `D_vm_keys`."
- `D_strict_host_keys` becomes `D_vm_keys — Why does ssh check a box's key and never a VM's?`, from
  this file's proposal, What the switch off gives up and Set aside; its cites move with it.
- `D_key_by_hostname` goes, and with it the guest agent's hostname in `locate` and, in the invariant
  on what comes from a VM, "as a hostname checked to be one, for ssh's key".
- The README's setup says that ssh has to know every box, not every VM, and what the switch is for.

## Decided (2026-12-15)

- **The box's key is always checked,** whatever its VMs' network and the switch. Horda's ssh to a
  box, on its own and inside each VM connection's `ProxyCommand`, keeps `StrictHostKeyChecking=yes`
  and the user's own files. An unknown or changed box key refuses the box and every VM on it, and
  nothing runs on the box: ssh stops before it logs in (`R_ssh_known_hosts`, `R_ssh_jump`). The
  clean verdict, the address and the way to the VM all come from the box, so they are worth what
  that check is worth. For the code:
  - The VM's lax options never go in a list that a box connection shares. ssh keeps the first value
    of an option, so they would make the box lax if put first, and do nothing if put after
    Horda's `yes`. A test checks that every command line to a box, the `ProxyCommand` included,
    has `StrictHostKeyChecking=yes` and no `/dev/null`.
  - A refused key is then always the box's, and the window's advice names the box and its
    `ssh tower`. Today any "Host key verification failed" gets the VM's advice, whose
    `ssh -J tower …` would ask to accept a box key that is missing while the user believes they
    accept the VM's.
- **The switch:** off by default. Off, Horda takes any key a VM shows; on, it connects only where
  the VM's network is clean, and takes any key there. No VM's key is accepted by hand, anywhere,
  and none is kept.
- **The promise** reads "**The host stays out of reach.** Nothing a VM sends can run code on the
  host through Horda.", in AGENTS.md since 2026-12-15. Horda no longer promises that one VM can't
  reach another through it: where the network isn't clean and the switch is off, one can take
  another's tab.
- The `web.local` lookup goes, `D_key_by_hostname` with it.
- No guest agent, not even as a fallback.
- An `IP` given, not learned: `CTRL_IP_LEARNING=dhcp` would spare the DHCP reservation, but a
  learned address doesn't show in the binding, and Horda would dial the lease again.
- While the VM boots, Horda waits for its lease as today, as a sign that it has booted, but dials
  the filter's `IP` where the network is clean. A forged lease only makes it try too early; that
  connection fails and is retried. The lease is a weak sign, forged or not: Ubuntu's cloud image
  takes it in the initramfs (`R_libvirt_spoofing`), well before sshd lets anybody log in, and each
  login refused meanwhile has the VM's sshd shut out the box's address for a while, every computer
  that goes through the box included (`R_sshd_boot`). So the build keeps the retries few and spaced
  past that, and the window says the VM is still starting rather than showing ssh's reset.
- The check runs in `locate`'s own `sh`; its time, with many VMs, is measured once it is built.
- A rule against VMs answering DHCP, which `clean-traffic` lets through, is virtui's call: it only
  keeps a VM off the network, never puts one in another's place.
