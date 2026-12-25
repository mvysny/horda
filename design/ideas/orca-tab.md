# What is left of Orca's tab

The first version is there: `D_orca`, `R_orca_serve`, `horda/orca.py`, `horda/ui/orca_tab.py`.

## Open

- **Upstream:** would Orca put its page into the tarball of the server alone? The server has the
  option for it, `--web-client-root`. The install would be 72 MB, without root and without GTK.
- **A folder's row could give Orca the project,** with `orca-ide repo add`, but nothing opens the page
  at it. An address for a project would be a change for upstream.
- `Q_general`: OpenCode and others have pages too. A tab for any port in a VM, with Orca's pairing
  the only special case?
- **The tab doesn't come back when Horda starts again:** it has no session in the VM to be found by,
  as Files.
