# A phone reaches all of a host's VMs with one key, by horda-herdr

The owner's idea, 2026-12-27: a program on the host that a phone with Herdr Mobile takes for herdr-core, and
that passes on what the VMs' cores say. It is a repository of its own,
[horda-herdr](https://github.com/mvysny/horda-herdr), and a Client of the Gateway as Horda is; why it is so,
and what it still needs, is told there. A first version worked
on 2026-12-27 with an iPhone and a throwaway host with two VMs.

The gain over a port for each VM: one key, one address, one fingerprint, a lost phone is one line; and it
works while the client machine sleeps. The price: an app that is closed source gets all VMs with one key.

**Horda's own part is paused (the owner, 2026-12-27),** with the terminals on herdr-core, `D_herdr_core`: that is
built, and waits in the branch `worktree-herdr`, PR 34. The phone's part goes on in horda-herdr. Until Horda's is
merged, its terminals are tmux's, which no phone shows: there are only those that the user starts with `hc`.

## What is left to do in Horda

- **Once it is on a real host:** `docs/herdr.md` sends the user there in place of the ports, which with
  `phone-access.md` and `R_port_to_vm` go, and `D_herdr_core` says so where it speaks of a hub.
- **Try it with Horda's own terminals:** they should be in spaces that are Horda's groups of tabs, by the
  label `horda_group`. The terminals of the trial weren't Horda's.

## Open

- **Does Horda connect to it as well?** Put off until it is built (the owner, 2026-12-27). Horda reaches each
  VM's core through the Gateway already, and needs more than terminals.
