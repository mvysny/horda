"""One box: how busy it is, and its VMs."""

import logging
from collections.abc import Callable

from gi.repository import Adw, GLib, Gtk

from horda import boxes, process, shell, ssh, wake
from horda.boxes import VM, Box, Report
from horda.colours import Colours
from horda.folders import Listing
from horda.guard import Guard
from horda.ui.vm_row import VMRow

RECONNECT_SECONDS = 5

QUIET_SECONDS = 5
"""How long the box's connection may say nothing after this computer woke up, with a report due
every two seconds, before it is taken for dead and made anew. Its clients would otherwise wait for
it until ssh noticed, 15 seconds, before connecting by themselves (R_ssh_master)."""


class BoxGroup(Adw.PreferencesGroup):
    """Watches its box for as long as its window is open, and connects again if that breaks.

    The connection that brings the reports is the box's master, which every other connection to the
    box goes through, and those to its VMs: see D_shared_connections.

    `on_folders` is called when a VM's folders changed, or `vms`, `problems` or `looking`;
    `on_remove` when the user wants the box gone. The computer Horda runs on can't be removed.
    `on_sessions` gets a VM's tmux sessions, see VMRow.
    """

    def __init__(
        self,
        box: Box,
        colours: Colours,
        guard: Guard,
        on_folders: Callable[[], None],
        on_remove: Callable[["BoxGroup"], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
    ) -> None:
        super().__init__(title=box.name)
        self.box = box
        self._colours = colours
        self._guard = guard
        self._on_folders = on_folders
        self._on_sessions = on_sessions
        self._rows: dict[str, VMRow] = {}
        self._shown: list[str] = []
        self._last: Report | None = None
        self._lines: list[str] = []
        self._stop: Callable[[], None] | None = None
        self._reconnect = 0
        self._quiet = 0
        """After a wake, the timer that makes the connection anew unless a report comes first."""
        self._unwake: Callable[[], None] = lambda: None

        self._cpu = Gtk.ProgressBar(show_text=True, text="CPU", valign=Gtk.Align.CENTER)
        self._memory = Gtk.ProgressBar(show_text=True, text="RAM", valign=Gtk.Align.CENTER)
        beside_title = Gtk.Box(spacing=18)
        beside_title.append(self._cpu)
        beside_title.append(self._memory)
        if box.host is not None:
            remove = Gtk.Button(
                icon_name="list-remove-symbolic",
                tooltip_text=f"Forget {box.name}; nothing changes on it",
                css_classes=["flat"],
            )
            remove.connect("clicked", lambda _: on_remove(self))
            beside_title.append(remove)
        self.set_header_suffix(beside_title)

        # Labels of our own: the group's description would read the box's words as markup.
        self._problem = Gtk.Label(
            wrap=True, xalign=0, visible=False, selectable=True, css_classes=["error"]
        )
        self._note = Gtk.Label(label="Connecting…", xalign=0, css_classes=["dim-label"])
        self.add(self._problem)
        self.add(self._note)
        # Not `notify::root`: a closed window keeps its widgets until Python lets go of it.
        self.connect("realize", lambda _: self._realized())
        self.connect("unrealize", lambda _: self._unrealized())

    @property
    def vms(self) -> list[VM]:
        """Those the box reported last, running or not; none while it can't be reached."""
        return [row.vm for row in self._rows.values()]

    @property
    def listings(self) -> dict[VM, Listing]:
        """The folders of every VM that answered."""
        return {row.vm: row.listing for row in self._rows.values() if row.listing is not None}

    @property
    def looking(self) -> bool:
        """Whether folders are still to come: the box hasn't reported, or a VM hasn't answered."""
        # _last is None until the first report since connecting, and again once that broke.
        connecting = self._last is None and not self._problem.get_visible()
        return connecting or any(row.looking for row in self._rows.values())

    @property
    def problems(self) -> list[str]:
        """What keeps folders of this box from being found, a line each."""
        problems = [f"{self.box.name}: {self._problem.get_label()}"] * self._problem.get_visible()
        for row in self._rows.values():
            if row.problem is not None:
                problems.append(f"{row.vm.label}: {row.problem}")
        return problems

    def refresh(self) -> None:
        """Asks the running VMs for their folders again."""
        for row in self._rows.values():
            row.refresh()

    def _realized(self) -> None:
        self._unwake = wake.watch(self._woken)
        self._watch()

    def _unrealized(self) -> None:
        self._unwake()
        self._unwake = lambda: None
        self._unwatch()

    def _watch(self) -> None:
        socket = ssh.box_socket(self.box)
        if socket is not None:
            try:
                ssh.fresh_socket(socket)
            except OSError as e:
                # The other connections then go alone, as each would without a master.
                logging.getLogger(__name__).warning("%s shares no connection: %s", self.box.name, e)
        command = ssh.on_box(self.box, boxes.REPORT_COMMAND, master=True)
        self._stop = process.follow(command, self._got_line, self._lost)

    def _unwatch(self) -> None:
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._forget_socket()
        if self._reconnect:
            GLib.source_remove(self._reconnect)
            self._reconnect = 0
        self._stop_waiting()

    def _forget_socket(self) -> None:
        """A killed ssh leaves its socket behind, and the clients would say so in their output,
        a terminal's too, before connecting by themselves (R_ssh_master)."""
        socket = ssh.box_socket(self.box)
        if socket is not None:
            socket.unlink(missing_ok=True)

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._stop is not None and not self._quiet:
            self._quiet = GLib.timeout_add_seconds(QUIET_SECONDS, self._too_quiet)

    def _too_quiet(self) -> bool:
        """Its clients that wait for it connect by themselves once it is gone. A connection that
        lasted the suspend is kept, with the pages that go through it."""
        self._quiet = 0
        self._unwatch()
        self._watch()
        return False  # once

    def _stop_waiting(self) -> None:
        if self._quiet:
            GLib.source_remove(self._quiet)
            self._quiet = 0

    def _got_line(self, line: str) -> None:
        self._stop_waiting()  # it still answers
        if line == "report":
            self._lines = []
        elif line == "end":
            try:
                self._show(boxes.parse_report(self.box, self._lines))
            except ValueError as e:
                self._complain(str(e))
        else:
            self._lines.append(line)

    def _lost(self, reason: str) -> None:
        """The connection ended: say why, and drop what may no longer be true."""
        self._stop = None
        self._forget_socket()
        self._stop_waiting()
        self._last = None
        for bar, name in ((self._cpu, "CPU"), (self._memory, "RAM")):
            bar.set_fraction(0)
            bar.set_text(name)
        self._show_vms(())
        self._note.set_visible(False)
        self._complain(ssh.advice_for_box(self.box, reason))

        def reconnect() -> bool:
            self._reconnect = 0
            self._watch()
            return False  # once

        self._reconnect = GLib.timeout_add_seconds(RECONNECT_SECONDS, reconnect)

    def _show(self, report: Report) -> None:
        first = self._last is None
        if self._last is not None:
            cpu = report.cpu_since(self._last)
            self._cpu.set_fraction(cpu)
            self._cpu.set_text(f"CPU {cpu:.0%}")
        self._last = report
        self._memory.set_fraction(report.memory_used / report.memory_total)
        used, total = (size / 2**30 for size in (report.memory_used, report.memory_total))
        self._memory.set_text(f"RAM {used:.1f} of {total:.0f} GiB")
        self._show_vms(report.vms)
        self._note.set_label("No VMs: `virsh list --all` shows none here.")
        self._note.set_visible(not report.vms and not report.problem)
        self._complain(report.problem)
        if first:
            self._on_folders()  # no longer `looking`, unless a VM is

    def _show_vms(self, vms: tuple[VM, ...]) -> None:
        for vm in vms:
            if vm.uuid in self._rows:
                self._rows[vm.uuid].update(vm)
            else:
                self._rows[vm.uuid] = VMRow(
                    vm, self._colours, self._guard, self._on_folders, self._on_sessions
                )
        uuids = [vm.uuid for vm in vms]
        if uuids == self._shown:
            return
        # The group can only append, so put all of them in again, in their order.
        for uuid in self._shown:
            self.remove(self._rows[uuid])
        for uuid in uuids:
            self.add(self._rows[uuid])
        for uuid in self._rows.keys() - set(uuids):
            del self._rows[uuid]
        self._shown = uuids
        self._on_folders()

    def _complain(self, problem: str) -> None:
        if problem == (self._problem.get_label() if self._problem.get_visible() else ""):
            return
        self._problem.set_label(problem)
        self._problem.set_visible(bool(problem))
        self._on_folders()
