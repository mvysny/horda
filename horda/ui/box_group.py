"""One box: how busy it is, and its VMs."""

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QMenu, QProgressBar, QToolButton, QWidget

from horda import boxes, process, shell, ssh, wake
from horda.boxes import VM, Box, Report
from horda.colours import Colours
from horda.folders import Listing
from horda.guard import Guard
from horda.ui.rows import Group, dim, label, tooltip
from horda.ui.vm_row import VMRow

RECONNECT_SECONDS = 5
METER = 1000
"""What a full meter counts."""

QUIET_SECONDS = 5
"""How long the box's connection may say nothing after this computer woke up, with a report due
every two seconds, before it is taken for dead and made anew. Its clients would otherwise wait for
it until ssh noticed, 15 seconds, before connecting by themselves (R_ssh_master)."""


class BoxGroup(Group):
    """Watches its box from the start until `stop`, and connects again if that breaks.

    The connection that brings the reports is the box's master, which every other connection to the
    box goes through, and those to its VMs: see D_shared_connections.

    `on_folders` is called when a VM's folders changed, or `vms`, `problems` or `looking`;
    `on_sessions` gets a VM's tmux sessions, `on_terminal` a VM for a terminal, see VMRow;
    `on_remove` is called when the user wants the box gone. The computer Horda runs on can't be
    removed.
    """

    def __init__(
        self,
        box: Box,
        colours: Colours,
        guard: Guard,
        on_folders: Callable[[], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
        on_terminal: Callable[[VM], None],
        on_remove: Callable[["BoxGroup"], None],
    ) -> None:
        super().__init__(box.name)
        self.box = box
        self._colours = colours
        self._guard = guard
        self._on_folders = on_folders
        self._on_sessions = on_sessions
        self._on_terminal = on_terminal
        self._rows: dict[str, VMRow] = {}
        self._shown: list[str] = []
        self._last: Report | None = None
        self._lines: list[str] = []
        self._stop: Callable[[], None] | None = None
        self._stopped = False
        self._quiet = QTimer(self, singleShot=True, interval=QUIET_SECONDS * 1000)
        """After a wake, makes the connection anew unless a report comes first."""
        self._quiet.timeout.connect(self._too_quiet)
        self._unwake = wake.watch(self._woken)

        self._cpu = _meter("CPU")
        self._memory = _meter("RAM")
        beside_title = QWidget()
        line = QHBoxLayout(beside_title)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(18)
        # Before the meters, which then end at the same place in every box, with a menu or without.
        if box.host is not None:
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
        self._watch()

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
        connecting = self._last is None and not self._problem.isVisibleTo(self)
        return connecting or any(row.looking for row in self._rows.values())

    @property
    def problems(self) -> list[str]:
        """What keeps folders of this box from being found, a line each."""
        shown = self._problem.isVisibleTo(self)
        problems = [f"{self.box.name}: {self._problem.text()}"] * shown
        for row in self._rows.values():
            if row.problem is not None:
                problems.append(f"{row.vm.label}: {row.problem}")
        return problems

    def refresh(self) -> None:
        """Asks the running VMs for their folders again."""
        for row in self._rows.values():
            row.refresh()

    def _more(self, remove: Callable[[], None]) -> QToolButton:
        """A ⋮ with what else there is to do with the box: forget it, the one thing so far."""
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        forget = menu.addAction(f"Forget {self.box.name}", remove)
        forget.setToolTip(tooltip(f"Nothing changes on {self.box.name}"))
        more = QToolButton(autoRaise=True)
        more.setText("\N{VERTICAL ELLIPSIS}")
        more.setToolTip(tooltip(f"More for {self.box.name}"))
        more.setMenu(menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        return more

    def stop(self) -> None:
        """The box is gone from the list, or the window closed: no more watching."""
        self._stopped = True
        self._unwake()
        self._unwake = lambda: None
        self._unwatch()
        for row in self._rows.values():
            row.stop()

    def _watch(self) -> None:
        if self._stopped:
            return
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
        self._quiet.stop()

    def _forget_socket(self) -> None:
        """A killed ssh leaves its socket behind, and the clients would say so in their output
        before connecting by themselves (R_ssh_master)."""
        socket = ssh.box_socket(self.box)
        if socket is not None:
            socket.unlink(missing_ok=True)

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._stop is not None and not self._quiet.isActive():
            self._quiet.start()

    def _too_quiet(self) -> None:
        """Its clients that wait for it connect by themselves once it is gone. A connection that
        lasted the suspend is kept, with the pages that go through it."""
        self._unwatch()
        self._watch()

    def _got_line(self, line: str) -> None:
        self._quiet.stop()  # it still answers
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
        self._quiet.stop()
        self._last = None
        for bar, name in ((self._cpu, "CPU"), (self._memory, "RAM")):
            bar.setValue(0)
            bar.setFormat(name)
        self._show_vms(())
        self._note.setVisible(False)
        self._complain(ssh.advice_for_box(self.box, reason))
        QTimer.singleShot(RECONNECT_SECONDS * 1000, self, self._watch)

    def _show(self, report: Report) -> None:
        first = self._last is None
        if self._last is not None:
            cpu = report.cpu_since(self._last)
            self._cpu.setValue(round(cpu * METER))
            self._cpu.setFormat(f"CPU {cpu:.0%}")
        self._last = report
        self._memory.setValue(round(report.memory_used / report.memory_total * METER))
        used, total = (size / 2**30 for size in (report.memory_used, report.memory_total))
        self._memory.setFormat(f"RAM {used:.1f} of {total:.0f} GiB")
        self._show_vms(report.vms)
        self._note.setText("No VMs: `virsh list --all` shows none here.")
        self._note.setVisible(not report.vms and not report.problem)
        self._complain(report.problem)
        if first:
            self._on_folders()  # no longer `looking`, unless a VM is

    def _show_vms(self, vms: tuple[VM, ...]) -> None:
        for vm in vms:
            if vm.uuid in self._rows:
                self._rows[vm.uuid].update_vm(vm)
            else:
                self._rows[vm.uuid] = VMRow(
                    vm,
                    self._colours,
                    self._guard,
                    self._on_folders,
                    self._on_sessions,
                    self._on_terminal,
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


def _meter(name: str) -> QProgressBar:
    """A meter that says what it measures and how far it is in its text."""
    meter = QProgressBar()
    meter.setRange(0, METER)
    meter.setValue(0)  # with no value, it would show no text at all
    meter.setFormat(name)
    meter.setFixedWidth(160)
    return meter
