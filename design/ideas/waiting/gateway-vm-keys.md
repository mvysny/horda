# The Gateway remembers each VM's key

**Waits for the Gateway to have run on the owner's own host for a while,** as that may still ask for
changes.

Nobody checks a VM's key today (`D_vm_keys`). The Gateway could remember it, by the VM's UUID. Where
the network is clean, a new key replaces the old one; where it isn't, a changed one is refused. So
nobody is asked, and a VM on a network that isn't clean is safer than now, until it is installed
anew.

A change of the Gateway's, which is made in its own repository.

- `Q_new_key`: how does the host's admin say that a VM on such a network was installed anew?
