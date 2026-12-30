# The Gateway spaces the logins that a VM refuses

Horda's part is done, see `D_booting_vm`. What is left is the Gateway's: the branch
`refused-login-pause` of mvysny/horda-gateway, which waits for the owner's review. After a refused
login it gives each request to that VM the same answer for 6 seconds, without another login, and says
in plain words what ssh says with a reset or with nothing.

Until then, a terminal tab on a VM that lacks the host's key, which tries again after 0, 1, 2, 5…
seconds, should earn sshd's shut-out (`R_sshd_boot`; not tried), and ssh's reset then takes the place
of the advice to put the key there.

Once it is in the Gateway's master, the submodule `tests/gateway` moves on, and this file goes.
