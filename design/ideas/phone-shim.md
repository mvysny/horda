# One key for a phone, for all of a host's VMs

The owner's idea, 2026-12-27: a program on the host that a phone with Herdr Mobile takes for
herdr-core, and that passes on what the VMs' cores say. If it is built, it takes the place of
`phone-access.md` and of the ports in `docs/herdr.md`.

```
phone ─ssh─▶ the user horda-phone on tower, tied to the shim ─ssh─▶ horda@localhost: report, run ─▶ hc in each VM
```

- **A user of its own, outside the group `libvirt`, and a Client of the Gateway as any other,** with a key
  in its list, as `gateway/design/architecture.md` asks of such a program. sshd ties the user to it with
  a `ForceCommand`. The Gateway doesn't change. It gets a repository of its own, as it changes at
  herdr-core's pace.
- **No daemon and nothing kept on the host:** a process for each login, with one `run` of `herdr-core
  connect` for each VM that runs, by the Gateway's `report`. It never starts a VM.
- **To the phone it is one core without joined machines,** as Herdr Mobile doesn't show those
  (`R_herdr_core`): each terminal's id has its VM in it, and channels and events are numbered anew.
  What a terminal prints passes unread.
- **It answers a list of methods and no others:** no `machine.*`, `file.*`, `server.stop`. That isn't a
  wall, as whoever types into a terminal has a shell in the VM. The host is closed by the `ForceCommand`.
- **It makes the layout, the document `herdr-app`:** a space `web: shop` for each of Horda's groups of
  tabs, by the label `horda_group`, whose terminals the VM's own document has in no space. Else a new
  space made on the phone hides all others. What the phone writes goes into the documents of the VMs
  that it changed.
- **A folder is shown with its VM before it,** `/web/home/alice/projects/shop`, which says where a new
  terminal goes.

The gain over a port for each VM: one key, one address, one fingerprint, a lost phone is one line; and it
works while the client machine sleeps. The price: a protocol to keep up with, 0.x but said only to
grow, and an app that is closed source gets all VMs with one key.

## Tried

2026-12-27, an iPhone with Herdr Mobile, over Tailscale, to a throwaway host with the real Gateway and
herdr-core 0.1.23 in one VM. In the shim's place was a pipe that merged nothing: a shell script that
passed on the app's own command as a `run` and took the Gateway's first line off. All of it worked:
the terminals and their statuses, an answer from the Inbox, typing, terminals made and ended, and
coming back by itself after a minute locked and after going from Wi-Fi to cellular. Spaces written into
the document by hand, named `web: shop`, were on the phone at once. What the app does is in `R_herdr_core`.

The same day, the same phone, on the first version of the shim itself, `horda-phone`, with two VMs that both
have a project `shop`: answers from the Inbox to both, new terminals, tabs and spaces in the right VM, and
a space that goes with its last terminal. By a script in the phone's place: a VM that is shut down takes
its terminals off the list, and they are back once it has booted.

## Open

- **It is 966 lines, for a program that opens every VM.** What can go, before it is on a real host?
- **No tests** but scripts that need a host with two VMs.
- Terminals that Horda made: the label is read, but none had it yet.
- The app killed and started again, and a phone that sleeps for hours.
- A pane of the VM's own document that shows a terminal of a machine joined to its core is lost once the
  phone writes the layout.
- What Android does: herdr#6514 was behind a forced command too, and wasn't met on the iPhone.
