# Horda is developed on Fedora alone, no longer on Ubuntu

The owner develops it on Fedora now, and CI no longer runs the gate with Ubuntu's packages: its
other job runs the tests on the Flatpak's, whose Qt is older than Fedora's too (`design/testing.md`,
"The Flatpak"). So nothing tests Ubuntu's Qt 6.10 and qtermwidget 2.3.0 but who develops there.

What would go: `tests/in-container ubuntu`, Ubuntu's part of `DEVELOPING.md`, its AppArmor profile
among it, and what the code does for qtermwidget 2.3.0, which has no links that programs set and no
colour for its cursor. Ubuntu in the VMs and on the hosts stays, and so does the Flatpak there.

`Q_ubuntu`: does it go?
