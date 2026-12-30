"""One host: how busy it is, and its VMs."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QMenu, QProgressBar, QWidget

from horda import shell
from horda.colours import Colours
from horda.folders import Listing
from horda.gateway import Keys
from horda.host_watch import HostWatch
from horda.hosts import VM, Report, VmHost
from horda.keeper import Kept
from horda.ui.cpu_meter import CpuMeter
from horda.ui.rows import Group, MenuButton, dim, label, tooltip
from horda.ui.vm_row import VMRow

METER = 1000
"""What a full memory meter counts."""
METER_WIDTH = 160


class HostGroup(Group):
    """Its host's reports, from the start until `stop`, which a HostWatch brings: how busy the host
    is, its VMs, and why there is no report, if there isn't.

    `on_folders` is called when a VM's folders changed, or `vms`, `problems` or `looking`;
    `on_sessions` gets a VM's sessions, `on_terminal` a VM for a terminal and `on_orca` one
    for its Orca, see VMRow;
    `on_remove` is called when the user wants the host gone.
    """

    def __init__(
        self,
        host: VmHost,
        colours: Colours,
        keys: Keys,
        kept: Kept,
        on_folders: Callable[[], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
        on_terminal: Callable[[VM], None],
        on_orca: Callable[[VM], None],
        on_remove: Callable[["HostGroup"], None],
    ) -> None:
        super().__init__(host.name)
        self.host = host
        self._colours = colours
        self._keys = keys
        self._kept = kept
        self._on_folders = on_folders
        self._on_sessions = on_sessions
        self._on_terminal = on_terminal
        self._on_orca = on_orca
        self._rows: dict[str, VMRow] = {}
        self._shown: list[str] = []
        self._last: Report | None = None

        self._cpu = CpuMeter()
        self._memory = QProgressBar()
        self._memory.setRange(0, METER)
        self._clear_memory()
        for meter in (self._cpu, self._memory):
            meter.setFixedWidth(METER_WIDTH)
        beside_title = QWidget()
        line = QHBoxLayout(beside_title)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(18)
        line.addWidget(self._more(lambda: on_remove(self)))
        line.addWidget(self._cpu)
        line.addWidget(self._memory)
        self.set_header_suffix(beside_title)

        self._problem = label(wrap=True, error=True)
        self._problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._problem.setVisible(False)
        self._note = label("Connecting…")
        dim(self._note)
        self.add(self._problem)
        self.add(self._note)
        self._watch = HostWatch(host, keys, self._show, self._complain, self._lost)

    @property
    def vms(self) -> list[VM]:
        """Those the host reported last, running or not; none while it can't be reached."""
        return [row.vm for row in self._rows.values()]

    @property
    def listings(self) -> dict[VM, Listing]:
        """The folders of every VM that answered."""
        return {row.vm: row.listing for row in self._rows.values() if row.listing is not None}

    @property
    def looking(self) -> bool:
        """Whether folders are still to come: the host hasn't reported, or a VM hasn't answered."""
        # _last is None until the first report since connecting, and again once that broke.
        connecting = self._last is None and not self._problem.isVisibleTo(self)
        return connecting or any(row.looking for row in self._rows.values())

    @property
    def problems(self) -> list[str]:
        """What keeps folders of this host from being found, a line each."""
        shown = self._problem.isVisibleTo(self)
        problems = [f"{self.host.name}: {self._problem.text()}"] * shown
        for row in self._rows.values():
            if row.problem is not None:
                boots = " is booting up…" if row.booting else ":"
                problems.append(f"{row.vm.label}{boots} {row.problem}")
        return problems

    def refresh(self) -> None:
        """Asks the running VMs for their folders again."""
        for row in self._rows.values():
            row.refresh()

    def list_sessions(self) -> None:
        """Asks the running VMs for their sessions anew."""
        for row in self._rows.values():
            row.list_sessions()

    def look_for_sessions(self) -> None:
        """Asks the running VMs whether they have more sessions by now."""
        for row in self._rows.values():
            row.look_for_sessions()

    def look_for_orca(self, vm: str) -> None:
        """Asks the VM of this id, if it is the host's, whether it has Orca by now."""
        for row in self._rows.values():
            if row.vm.id == vm:
                row.look_for_orca()

    def _more(self, remove: Callable[[], None]) -> MenuButton:
        """A ⋮ with what else there is to do with the host: forget it, the one thing so far."""
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        forget = menu.addAction(f"Forget {self.host.name}", remove)
        forget.setToolTip(tooltip(f"Nothing changes on {self.host.name}"))
        return MenuButton(f"More for {self.host.name}", menu, text="\N{VERTICAL ELLIPSIS}")

    def stop(self) -> None:
        """The host is gone from the list, or the window closed: no more watching."""
        self._watch.stop()
        for row in self._rows.values():
            row.stop()

    def _lost(self, problem: str) -> None:
        """The connection ended: says why, and drops what may no longer be true."""
        self._last = None
        self._cpu.clear()
        self._clear_memory()
        self._show_vms(())
        self._note.setVisible(False)
        self._complain(problem)

    def _show(self, report: Report) -> None:
        last, self._last = self._last, report
        if last is not None:
            self._cpu.show_use(report.cores_since(last), report.cores)
        self._memory.setValue(round(report.memory_used / report.memory_total * METER))
        used, total = (size / 2**30 for size in (report.memory_used, report.memory_total))
        self._memory.setFormat(f"RAM {used:.1f} of {total:.0f} GiB")
        self._show_vms(report.vms)
        for row in self._rows.values():
            row.show_cpu(None if last is None else report.vm_cores_since(last, row.vm))
        self._note.setText("No VMs: `virsh -c qemu:///system list --all` shows none there.")
        self._note.setVisible(not report.vms and not report.problem)
        self._complain(report.problem)
        if last is None:
            self._on_folders()  # no longer `looking`, unless a VM is

    def _show_vms(self, vms: tuple[VM, ...]) -> None:
        for vm in vms:
            if vm.uuid in self._rows:
                self._rows[vm.uuid].update_vm(vm)
            else:
                self._rows[vm.uuid] = VMRow(
                    vm,
                    self._colours,
                    self._keys,
                    self._kept,
                    self._on_folders,
                    self._on_sessions,
                    self._on_terminal,
                    self._on_orca,
                )
        uuids = [vm.uuid for vm in vms]
        if uuids == self._shown:
            return
        # Put all of them in again, in their order.
        for uuid in self._shown:
            self.remove(self._rows[uuid])
        for uuid in uuids:
            self.add(self._rows[uuid])
            self._rows[uuid].show()
        for uuid in self._rows.keys() - set(uuids):
            self._rows.pop(uuid).stop()
        self._shown = uuids
        self._on_folders()

    def _complain(self, problem: str) -> None:
        if problem == (self._problem.text() if self._problem.isVisibleTo(self) else ""):
            return
        self._problem.setText(problem)
        self._problem.setVisible(bool(problem))
        self._on_folders()

    def _clear_memory(self) -> None:
        self._memory.setValue(0)  # with no value, it would show no text at all
        self._memory.setFormat("RAM")
