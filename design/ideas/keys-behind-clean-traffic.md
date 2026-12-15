# A VM's key needs no acceptance where its box's filter says who answers

Today ssh on each computer that runs Horda has to know each VM's key, accepted by hand once
(`D_strict_host_keys`): with two laptops, two acceptances per VM, and both again after a VM is
reinstalled. The check is there because the box's `ssh -W` dials an address, and on libvirt's
default network any VM with root can answer at another VM's address (`R_libvirt_spoofing`). The box
is trusted; its network isn't. libvirt's `clean-traffic` filter makes it so, and Horda can see from
the box whether it does.

## The proposal

1. **Where the network is clean, Horda takes whatever key the VM shows.** Clean means every port of
   the VM's bridge has `clean-traffic` with an `IP` of its own, and no other port has the VM's.
   Horda then dials that `IP`, read from the VM's filter and not from the DHCP lease, and runs ssh
   with `StrictHostKeyChecking=no`, `/dev/null` for `UserKnownHostsFile` and
   `GlobalKnownHostsFile`, and `KnownHostsCommand=none`. No known key is consulted, so one that
   contradicts the VM's, in the user's files or in Horda's, changes nothing: a reinstalled VM just
   connects. No key is kept, nothing is accepted, and the hostname lookup of `D_key_by_hostname`
   isn't needed there.
2. **Elsewhere, as today:** ssh checks the key, under `web.tower`, and refuses an unknown or changed
   one. The window says what happened and names the VMs on the bridge without the filter. It asks
   the box's admin to add it, with virtui; failing that, it says how to check the key by hand: on
   the VM's own screen, `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`, compared with the
   fingerprint ssh shows; for a stale key, the `ssh-keygen -f <file> -R web.tower` that ssh's own
   message prints; then the `ssh` that accepts it. Horda runs none of these. The accepted keys
   go to `~/.ssh/known_hosts.horda` (see Decided).
3. **virtui's health check learns to add the filter**
   ([virtui#8](https://github.com/mvysny/virtui/issues/8)): a DHCP reservation in the network for the
   VM's MAC and address, and `<filterref filter='clean-traffic'><parameter name='IP' value='…'/>`
   in its interface, live and in its config.

The filter is worth having without Horda: the admin's own `ssh 192.168.122.5` on the box reaches
the right VM too. By address only: the names in dnsmasq's DNS still come from each VM's DHCP
request.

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
unlike the detection set aside below. A bridge to the LAN has the physical NIC among its ports,
without a filter, so a bridged VM is never clean; nor is a bridge that a VM of somebody's own
libvirt session joined through qemu-bridge-helper.

Each condition comes from what the test VMs did (`R_libvirt_spoofing`):

- **Every port, not the VM's:** the filter on `phone` is what keeps `phone` off `web`'s address.
- **An `IP` given:** without one, the filter allows the first address the VM sends from after it
  starts, even one that another VM's filter has. A `phone` started with `web`'s address got it,
  `web`'s filter pinned to it notwithstanding.
- **No duplicates:** libvirt takes the same `IP` on two ports.
- **The address from the filter, not the lease:** `clean-traffic` lets DHCP requests out whatever
  MAC they name, so a lease under `web`'s MAC may be `phone`'s doing (unverified).
- **`/dev/null` for both files, and no `KnownHostsCommand`:** a stale key in the user's files, or
  from a command in their config, has ssh print "REMOTE HOST IDENTIFICATION HAS CHANGED" at each
  connection, into terminals too (`R_ssh_known_hosts`). Port forwards survive it
  (`R_ssh_forward`).

## What the filter costs a VM

For the window's advice and virtui's:

- Only IPv4 and ARP pass: no IPv6, and containers or nested VMs bridged inside the VM with MACs of
  their own lose their network.
- The VM keeps its address; another one set inside it is dropped.
- A VM can still answer another's DHCP request and hand it an address that its filter drops: it can
  take `web` off the network, but not pose as it.

## Set aside

- **Trust whatever answers at the address, with no filter.** On the test VMs, one with root took the
  other's address by gratuitous ARP and answered the box's ssh (`R_libvirt_spoofing`). What hand
  acceptance really guards against is a changed key, which is just what such a VM shows; trusting
  every key drops that. The VM would get `web`'s tab: what is typed there, and `web`'s browser
  session with its code-server cookie (`D_code_server_password`), which logs in to `web`'s
  code-server wherever that listens beyond loopback.
- **Detect the takeover from the box's ARP table and bridge.** The address's MAC, that MAC's port
  and each VM's port do show who answers. But it is a sample, not a lock: a `phone` that knows the
  check takes the address after it, and the page's first request carries the cookie before an alarm
  could. It may come back for one use: naming who answers when ssh refuses a key (see Decided).
- **The box hands over the VM's key from its guest agent** (this file's former proposal). It works
  on any network with no admin, but Fedora's SELinux refuses the read (`R_qemu_ga_files`), each boot
  taints the VM, a `locate` takes nine more `virsh` calls, Horda keeps a known_hosts file of its own,
  and it protects only Horda, not the admin's own ssh. Not as a fallback either, where the network
  isn't clean: accepting by hand there is what makes the filter worth asking for.
- **vsock instead of the address:** the box would reach the VM by its CID, which only that VM
  answers. Each VM would need a vsock device, an sshd on vsock (systemd 256 sets one up by itself, as
  I recall) and socat on the box. Not tried.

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

The name Horda keeps a key under, `web.tower`, doesn't change with the address, so the lines for
`*.tower` in `~/.ssh/known_hosts` can be copied to another computer as they are; in a hashed file,
`ssh-keygen -F web.tower` finds them. Once keys go to `~/.ssh/known_hosts.horda`, the whole file
can be copied.

## Decided (2026-12-15)

- **The box's key is always checked,** whatever its VMs' network. Horda's ssh to a box, on its own
  and inside each VM connection's `ProxyCommand`, keeps `StrictHostKeyChecking=yes` and the user's
  own files. An unknown or changed box key refuses the box and every VM on it, and nothing runs on
  the box: ssh stops before it logs in (`R_ssh_known_hosts`, `R_ssh_jump`). The clean verdict, the
  address and the way to the VM all come from the box, so they are worth what that check is worth.
  For the code:
  - The VM's lax options never go in a list that a box connection shares. ssh keeps the first value
    of an option, so they would make the box lax if put first, and do nothing if put after
    Horda's `yes`. A test checks that every command line to a box, the `ProxyCommand` included,
    has `StrictHostKeyChecking=yes` and no `/dev/null`.
  - The window's advice reads whose key failed from ssh's message: the box's name, or `web.tower`.
    Today any "Host key verification failed" gets the VM's advice, and its `ssh -J tower …` would
    ask to accept a box key that is missing while the user believes they accept the VM's.

- The invariant "Horda never accepts an ssh key", in AGENTS.md and the README's setup, becomes:
  "Horda accepts a VM's key only where every port of its bridge has `clean-traffic` with an address
  of its own; elsewhere ssh refuses an unknown one, and the window says how the user accepts it."
- The `web.local` lookup goes, `D_key_by_hostname` with it: where the network isn't clean, each VM
  is accepted once under `web.tower`.
- No guest agent, not even as a fallback.
- An `IP` given, not learned: `CTRL_IP_LEARNING=dhcp` would spare the DHCP reservation, but a
  learned address doesn't show in the binding, and Horda would dial the lease again.
- While the VM boots, Horda waits for its lease as today, as a sign that it has booted, but dials
  the filter's `IP`. A forged lease only makes it try too early; that connection fails and is
  retried. The lease is a weak sign, forged or not: Ubuntu's cloud image takes it in the initramfs
  (`R_libvirt_spoofing`), well before sshd lets anybody log in, and each login refused meanwhile
  has the VM's sshd shut out the box's address for a while, every computer that goes through the
  box included (`R_sshd_boot`). So the build keeps the retries few and spaced past that, and the
  window says the VM is still starting rather than showing ssh's reset.
- Naming who answers when ssh refuses a key (the box's ARP table, `bridge fdb show`,
  `virsh domiflist`) comes later, if at all: a clearer message, not a defence.
- The check runs in `locate`'s own `sh`; its time, with many VMs, is measured once it is built.
- A rule against VMs answering DHCP, which `clean-traffic` lets through, is virtui's call: it only
  keeps a VM off the network, never puts one in another's place.

- **Keys accepted by hand go to `~/.ssh/known_hosts.horda`.** It is listed first in
  `UserKnownHostsFile`, the user's own files after it, as `ssh -G` prints them, in the connections
  and in the command that the window gives for accepting. ssh adds an accepted key to the first
  file and makes it if there is none (`R_ssh_known_hosts`), so the user's file gets no more
  `*.tower` lines; those accepted there before still count, as do the user's `@revoked` lines.
  Setting `UserKnownHostsFile` also turns off `UpdateHostKeys`, which until then may add a VM's
  other keys to the user's file. Why `~/.ssh` and not Horda's state folder: the file holds the
  user's own acceptances, written by their own ssh at their command, never by Horda; it belongs
  with ssh's other trust, in the same backups, and `~/.ssh` exists wherever ssh keys do.
- **A network that stops being clean brings the key check back, and a key that doesn't match is
  refused.** Keys seen while the network was clean aren't kept, so a VM reinstalled meanwhile shows
  a key other than the one accepted before, once a VM without the filter joins the bridge. Nothing
  vouches for that key any more. The window says the network isn't clean now, names the VM without
  the filter, and says the VM's key differs from the one accepted before. The ways out are the
  filter, after which the VM connects without asking, or checking the new key on the VM's own
  screen, removing the old line with the `ssh-keygen -R` that ssh prints, and accepting the new
  one. Why not have Horda write each key seen under the filter into `~/.ssh/known_hosts.horda`, so
  the change goes unnoticed: that file would no longer hold only the user's acceptances, and Horda
  would write to `~/.ssh` after all.
- When the network is clean again, the old line no longer matters: no file is read there.
