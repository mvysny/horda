# A testbed of the Gateway's own

The owner's idea for the Gateway's repository (2026-12-23): a box to break, driven by a dummy Client
that is easier to drive than Horda. The Client is there, `tests/bin/client` in that repository. The
box is still Horda's, `tests/vms/box`, so whoever works on the Gateway needs a checkout
of Horda too. The script needs nothing else of Horda's, so it can move there as it is.
