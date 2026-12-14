# The box vouches for its VMs' keys

Today ssh on each computer that runs Horda has to know each VM's key, accepted by hand once
(`D_strict_host_keys`): with two laptops, two acceptances per VM, and both again after a VM gets new
keys. The box already knows which VM is which. Ask it.

## The proposal

The connection stays as it is, from this computer to the VM, through `ssh -W` on the box
(`R_ssh_jump`). Only the key comes from the box. In the `locate` call that already asks the box for
the VM's address and hostname, the box also asks the VM's guest agent for
`/etc/ssh/ssh_host_{ed25519,ecdsa,rsa}_key.pub` (`R_qemu_ga_files`). Horda writes what it gets into
a known_hosts file of its own, under `own_key_name` in lower case, and lists that file for ssh
beside the user's. A key in either file lets the VM in (`R_ssh_known_hosts`), so a key the user
accepted by hand keeps working, and a `@revoked` line of the user's still wins.

When the agent doesn't answer, or refuses, it is today's behaviour: ssh checks the user's files, and
the window says how to accept the key.

Why it is as safe as accepting by hand: what `D_strict_host_keys` guards against is a taken-over VM
answering at a new VM's address. The key now comes from the right VM, by its UUID, over that VM's
own channel, through a box that ssh already checks: the reasoning `D_key_by_hostname` uses for the
hostname. Whoever answers at the address has to show that key. A taken-over VM can only give a key
for itself, and it is taken over already. The box owns the VM's disks and memory, so taking its word
loses nothing that wasn't lost already.

What the agent sends is the VM's word. Horda keeps a line only if its type is one Horda knows and
its base64 decodes to a key of that same type, and writes `<own_key_name> <type> <base64>` with
nothing of the VM's comment: a newline there could add a key under another VM's name, or
`@cert-authority *`. The name is always Horda's.

## Rejected: the box runs ssh to the VM

`ssh tower ssh web …`, with the box's known_hosts and the box's key, so this computer needs neither:

- The box's known_hosts needs a name for the VM that no other VM gets tomorrow; keys accepted there
  under `192.168.122.x` are the trap that `D_strict_host_keys` avoids.
- code-server's forward takes two hops: a port taken on the box per computer and VM.
- Every command goes through two login shells, either of which may be bash or fish; a terminal needs
  `-tt`; `BatchMode`, `EscapeChar=none` and the rest are needed on the box's ssh as well.
- The VMs authorize the box's key instead of this computer's.
- `ssh.py` and the tests' sshd get rewritten.

## Until then

The name Horda keeps a key under, `web.tower`, doesn't change with the address, so the lines for
`*.tower` in `~/.ssh/known_hosts` can be copied to another computer as they are; in a hashed file,
`ssh-keygen -F web.tower` finds them.

## Open questions

- `Q_promise`: "Horda never accepts an ssh key", in AGENTS.md's invariants and the README's setup,
  becomes "Horda takes a VM's key from its box, and from nowhere else". The owner's call.
- `Q_selinux`: a Fedora VM refuses the read, as SELinux keeps the agent from `sshd_key_t`
  (`R_qemu_ga_files`; seen on `horda-fedora` and on a VM of the owner's). Each Fedora VM then needs
  a step of its own, and the window says which when the read is refused. Either
  `setsebool -P virt_qemu_ga_read_nonsecurity_files 1`, which lets the agent read every file that
  isn't security-related, the private host key among them: nothing the box hasn't got, as it can
  read the VM's disk, but broad. Or a copy of the `.pub` files in a folder of their own under
  `/etc`, `etc_t`, which the agent reads without the boolean: narrow, but Horda would read the
  copy, which goes stale when the keys change. Stale fails safe, ssh refusing the VM's new key; a
  systemd path unit that copies on each change keeps it fresh. Which, or both?
- `Q_taint`: the first `qemu-agent-command` in each run of a VM taints it, one line in libvirtd's
  log (`R_qemu_ga_files`), and virsh(1) strongly discourages the command; libvirt has no API for a
  guest's files. Harmless, but on the owner's own VMs, each boot. Acceptable?
- `Q_file`: how the file reaches ssh. `UserKnownHostsFile` replaces the user's setting, so Horda
  would list the user's files too, as `ssh -G` prints them; `GlobalKnownHostsFile` replaces the
  system's; `KnownHostsCommand` (OpenSSH 8.5) adds to both, but runs a command. The file lives under
  `$XDG_RUNTIME_DIR`, rewritten by each `locate`, never in `~/.ssh/known_hosts`.
- `Q_local_name`: with the key from the agent, the lookup under `web.local` (`D_key_by_hostname`) is
  needed only where the agent gives the hostname but not the key, as in a Fedora VM without the
  boolean. Dropping it elsewhere ends the "REMOTE HOST IDENTIFICATION HAS CHANGED" that a stale
  `web.local` key gives. Keep it for that case only, or drop it?
- `Q_mismatch`: the agent gives one key, and the VM's address shows another: something else answers
  there. The window says so, rather than advising to accept the key.
- `Q_other_paths`: an sshd with its `HostKey` elsewhere: the three default paths find nothing, and
  it is today's behaviour. Good enough?
- `Q_cost`: open, read and close for three keys is nine `virsh` calls on the box, in one `sh` loop,
  each with `--timeout`. How much does that add to `locate`, above all when the agent doesn't
  answer?
