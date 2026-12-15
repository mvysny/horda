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
   with `StrictHostKeyChecking=no` and `/dev/null` for `UserKnownHostsFile` and
   `GlobalKnownHostsFile`. No key is kept, nothing is accepted, and the hostname lookup of
   `D_key_by_hostname` isn't needed there.
2. **Elsewhere, as today:** ssh checks the key against the user's files and refuses an unknown or
   changed one. The window says what happened and names the VMs on the bridge without the filter. It
   asks the box's admin to add it, with virtui; failing that, it says how to check the key by hand:
   on the VM's own screen, `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`, compared with the
   fingerprint ssh shows; `ssh-keygen -R web.tower` for a stale key; then the `ssh` that accepts it.
   Horda runs none of these.
3. **virtui's health check learns to add the filter:** a DHCP reservation in the network for the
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
- **`/dev/null` for both files:** a stale key in the user's has ssh print "REMOTE HOST
  IDENTIFICATION HAS CHANGED" at each connection, into terminals too. Port forwards survive it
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
  could. Kept for one use, `Q_mismatch`.
- **The box hands over the VM's key from its guest agent** (this file's former proposal). It works
  on any network with no admin, but Fedora's SELinux refuses the read (`R_qemu_ga_files`), each boot
  taints the VM, a `locate` takes nine more `virsh` calls, Horda keeps a known_hosts file of its own,
  and it protects only Horda, not the admin's own ssh. Back as `Q_agent_fallback` if accepting by
  hand proves too much.
- **vsock instead of the address:** the box would reach the VM by its CID, which only that VM
  answers. Each VM would need a vsock device, an sshd on vsock (systemd 256 sets one up by itself, as
  I recall) and socat on the box. Not tried.

## Until then

The name Horda keeps a key under, `web.tower`, doesn't change with the address, so the lines for
`*.tower` in `~/.ssh/known_hosts` can be copied to another computer as they are; in a hashed file,
`ssh-keygen -F web.tower` finds them.

## Open questions

- `Q_promise`: "Horda never accepts an ssh key", in AGENTS.md's invariants and the README's setup,
  becomes "Horda accepts a VM's key only where every port of its bridge has `clean-traffic` with an
  address of its own". The wording, and how the README's setup asks for the filter.
- `Q_booting`: with the address from the filter, Horda knows it before the VM has booted, where
  today "it has no network address yet" covers that time. How does the window tell a VM still
  booting from one that doesn't answer?
- `Q_local_name`: on a network that isn't clean, keep the `web.local` lookup (`D_key_by_hostname`),
  or drop it, so that the user accepts each VM once under `web.tower`?
- `Q_mismatch`: when ssh refuses a key on a network that isn't clean, the window could name who
  answers at the address: its MAC in the box's ARP table, that MAC's port in `bridge fdb show`, that
  port's VM in `virsh domiflist`. Worth it, or only "the key changed"?
- `Q_agent_fallback`: on a network that isn't clean, take the key from the guest agent rather than
  from the user's hand?
- `Q_learning_dhcp`: instead of a given `IP`, `CTRL_IP_LEARNING=dhcp` with `DHCPSERVER` set to the
  network's own: the filter would allow what dnsmasq handed the VM, with no reservation to make. But
  a learned address doesn't show in the binding, so Horda would dial the lease again. Not tried.
- `Q_cost`: the check is three commands plus one `nwfilter-binding-dumpxml` per port. How long does
  it take with twenty VMs, and can the bindings' XML come in one call?
- `Q_dhcp_server`: should virtui also add a rule against VMs answering DHCP, which `clean-traffic`
  lets through? Outside Horda's promise: it keeps VMs off the network, it doesn't put one in
  another's place.
