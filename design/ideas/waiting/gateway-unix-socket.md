# The client machine's own VMs without an sshd

**Waits for the Gateway to have run on the owner's own host for a while,** as that may still ask for
changes.

The client machine is a host as any other, `localhost`, and needs an sshd for it
(`D_virsh_over_ssh`). Instead, systemd could start the same Gateway for each connection to a unix
socket, with the user's home hidden from it.

A change of the Gateway's above all, which is made in its own repository. A Flatpak would have to
share the socket.
