"""One VM in its host's list."""

import time
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QLabel, QMenu

from horda import folders, orca, process, shell, ssh
from horda.colours import Colours
from horda.gateway import Keys
from horda.hosts import VM, State
from horda.keeper import Kept
from horda.state import StateError
from horda.ui.dot import dot, ring
from horda.ui.rows import Button, MenuButton, Row, Spinner, dim, label, tooltip
from horda.way import Way

RETRY_SECONDS = 2
"""How soon to ask again a VM that didn't answer; each further time waits twice as long."""
MOST_RETRY_SECONDS = 60
BOOT_RETRY_SECONDS = 5
"""How soon to ask again a VM that boots. Its sshd may refuse the login meanwhile, and refusals this
far apart never have it shut the host out (R_sshd_boot)."""
BOOT_SECONDS = 180
"""How long a VM that doesn't answer is said to boot. One that never lets its host in isn't asked
every few seconds for ever."""
STATUS = "vm-status"
"""The object name of the label in front of a VM that says its state."""
ICONS = {
    State.RUNNING: ("▶", "#2ec27e"),
    State.OFF: ("■", None),
    State.OTHER: ("⏸", None),
}
"""The sign of each state, and its colour; None for the text's, dimmed."""


class VMRow(Row):
    """What the VM is doing, buttons to start it, to open a terminal in it and to shut it down,
    and its colour, which the user may change. While it runs, the row knows its folders, if the
    Gateway lets Horda in.

    The state is a sign in front of the colour, as the host reported it last: a green ▶ for a VM
    that runs, a grey ■ or ⏸ for one that doesn't, whose name is dimmed too. The buttons say in
    words what they do. Icons alone, a green ▶ that started the VM and a red ■ that shut it down,
    were read as its state, the opposite one. Start and Shut down come last, so that the VM's power
    is at the same end of the row whether it runs or not.

    Terminal hands the VM to `on_terminal`, for a shell in its home folder, where the owner looks
    after the VM, see D_vm_upkeep; the tab starts a VM that is off. It is gone while the VM starts
    or shuts down.

    Orca hands the VM to `on_orca`, for the page of its Orca. It is there only while the VM runs and
    its login shell finds Orca, see `look_for_orca`.

    Before the buttons, how many of the host's cores it uses: where the host's meter says that
    something runs, this says where.

    `on_folders` is called whenever `listing` or `problem` changed. `on_sessions` gets the VM's
    sessions, those that `kept` says, and what was wrong with them: when it first answered, and
    again after `list_sessions` and `look_for_sessions`. They are asked for before the folders, so
    that they get their tabs also if the folders can't be listed. `stop` ends what the row asks.
    """

    def __init__(
        self,
        vm: VM,
        colours: Colours,
        keys: Keys,
        kept: Kept,
        on_folders: Callable[[], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
        on_terminal: Callable[[VM], None],
        on_orca: Callable[[VM], None],
    ) -> None:
        super().__init__(selectable=True)
        self.vm = vm
        self._way = Way(vm, keys)
        self.listing: folders.Listing | None = None
        """The VM's folders, or None as long as it hasn't answered."""
        self.problem: str | None = None
        """Why the VM didn't answer, if it didn't."""
        self._on_folders = on_folders
        self._on_sessions = on_sessions
        self._sessions_known = False
        self._kept = kept
        self._asked = kept.by
        """What keeps the sessions that the VM was asked for last."""
        self._looking_for_sessions = False
        self._has_orca = False
        self._orca_asked = False
        """Whether the VM answered whether it has Orca since it was last seen to change."""
        self._stopped = False
        self._asking = False
        self._retry_seconds = RETRY_SECONDS
        self._retry = QTimer(self)
        """Asks again a VM that didn't answer. One for all of the row's asking, as a search asks
        between two tries: with a timer for each, both went on, and the logins came closer together
        than sshd takes."""
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self.refresh)
        self._was_off = vm.state is State.OFF
        """The VM was off when it last didn't run, so once it runs, it boots."""
        self._booting_since: float | None = None
        """When the host reported that the VM runs after it was off, until it first answers, or for
        BOOT_SECONDS. None also for one that ran when Horda first heard of it, or that restarts from
        inside: the host doesn't tell."""
        self._starting = False
        """Start was clicked, and the host hasn't reported the VM changed since."""
        self._start_problem: str | None = None
        """Why virsh didn't start the VM, until the VM changes or Start is clicked again."""
        self._just_started = False
        """virsh started the VM and the host hasn't reported since. Its next report is shown even
        if the VM is as it was: off, if it ended before that report."""
        self._asking_down = False
        """virsh is asking the VM to shut down. Once it did, the user may ask again."""
        self._shutting_down = False
        """The VM was asked to shut down, and the host hasn't reported it off since."""
        self._shutdown_problem: str | None = None
        """Why virsh didn't ask the VM to shut down, until the VM changes."""
        self._cpu = label()
        self._cpu.setToolTip(tooltip(f"How much of its host's processors {vm.name} uses"))
        self._cpu.setVisible(False)
        dim(self._cpu)
        self._start = Button("Start")
        self._start.clicked.connect(self._start_vm)
        self._waiting = Spinner()
        self._waiting.setVisible(False)
        self._terminal = Button("Terminal")
        self._terminal.setToolTip(tooltip(f"A shell in the home folder of {vm.name}"))
        self._terminal.clicked.connect(lambda: on_terminal(self.vm))
        self._orca = Button("Orca")
        self._orca.setToolTip(
            tooltip(f"The page of Orca in {vm.name}, with all its projects. Experimental")
        )
        self._orca.clicked.connect(lambda: on_orca(self.vm))
        self._shutdown = Button("Shut down")
        self._shutdown.clicked.connect(self._shut_down)
        for suffix in (
            self._cpu,
            self._waiting,
            self._terminal,
            self._orca,
            self._start,
            self._shutdown,
        ):
            self.add_suffix(suffix)

        self._colours = colours
        self._colour_problem: str | None = None
        menu = QMenu(self)
        menu.addAction("Pick a colour automatically", lambda: self._set_colour(colours.another(vm)))
        menu.addAction("Choose a colour…", self._choose_colour)
        menu.addAction("No colour", lambda: self._set_colour(None))
        self._colour = MenuButton(f"The colour of {vm.name}'s tabs", menu)
        self._status = QLabel()
        self._status.setObjectName(STATUS)
        self._status.setFixedWidth(16)
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.add_prefix(self._status)
        self.add_prefix(self._colour)
        self._keep_colour(lambda: colours.give(vm))

        self._describe()
        self.refresh()

    def update_vm(self, vm: VM) -> None:
        """Takes the same VM in its present state."""
        if vm == self.vm and not self._just_started:
            return
        self._just_started = False
        self._retry.stop()
        self.vm = vm
        self._booting_since = None
        if vm.state is State.OFF:
            self._was_off = True
        elif vm.state is State.RUNNING:
            if self._was_off:
                self._booting_since = time.monotonic()
            self._was_off = False
        self._starting = False
        self._start_problem = None
        # Not when it is shutting down, which may be a state of its own for a moment.
        self._shutting_down = self._shutting_down and vm.state is not State.OFF
        self._shutdown_problem = None
        self.listing = self.problem = None
        self._retry_seconds = RETRY_SECONDS
        self._has_orca = self._orca_asked = False
        self._changed()
        self.refresh()

    def show_cpu(self, cores: float | None) -> None:
        """How many cores the VM uses; None if nobody knows, as of one that is off."""
        self._cpu.setText("" if cores is None else f"{cores:.1f} cores")
        self._cpu.setVisible(cores is not None)

    def stop(self) -> None:
        """The row is gone, or the window: nothing more is asked."""
        self._stopped = True
        self._retry.stop()

    @property
    def looking(self) -> bool:
        """Whether the VM runs and hasn't answered yet, so its folders are still to come."""
        return self.vm.state is State.RUNNING and self.listing is None and self.problem is None

    @property
    def booting(self) -> bool:
        """Whether the VM is taken to boot still, so that no answer is nothing wrong yet."""
        return self._booting_since is not None

    def refresh(self) -> None:
        """Asks a running VM for its folders; the old ones stay, also if it doesn't answer. Before
        the first time, for its sessions."""
        if self.vm.state is not State.RUNNING or self._asking or self._stopped:
            return
        self._retry.stop()
        self._asking = True
        if self._sessions_known:
            self._ask_folders()
        else:
            self._asked = self._kept.by
            self._way.ask_sh(self._asked.LIST_COMMAND, self._got_sessions)

    def list_sessions(self) -> None:
        """Asks a running VM for its sessions anew, as another program keeps them now; after what it
        is being asked, if anything."""
        self._sessions_known = False
        self.refresh()

    def look_for_sessions(self) -> None:
        """Asks a running VM whether it has more sessions by now, such as one that a phone started.
        `on_sessions` gets them all; nothing is said of a VM that doesn't answer. Not before it
        first said which it has, as it is being asked that anyway."""
        known = self._sessions_known and not self._looking_for_sessions
        if self.vm.state is not State.RUNNING or self._stopped or not known:
            return
        self._looking_for_sessions = True
        keeper = self._kept.by

        def answered(answer: process.Answer) -> None:
            self._looking_for_sessions = False
            if self._stopped or answer.error is not None or keeper is not self._kept.by:
                return
            if self.vm.state is State.RUNNING:
                sessions = keeper.parse_sessions(answer.output.decode(errors="replace"))
                self._on_sessions(self.vm, sessions, None)

        self._way.ask_sh(keeper.LIST_COMMAND, answered)

    def look_for_orca(self) -> None:
        """Asks a running VM whether it has Orca, unless it is known to: the user may have installed
        it since. Not before the VM first answered that, as it is asked with its folders then."""
        if self.vm.state is State.RUNNING and self._orca_asked and not self._has_orca:
            self._ask_orca()

    def _ask_orca(self) -> None:
        self._way.ask_sh(orca.FIND_COMMAND, self._got_orca)

    def _got_orca(self, answer: process.Answer) -> None:
        if self._stopped or self.vm.state is not State.RUNNING:
            return
        if answer.status in (ssh.FAILED, None):
            return  # it is asked again with the folders
        self._orca_asked = True
        if orca.parse_found(answer.output) and not self._has_orca:
            self._has_orca = True
            self._describe()

    def _ask_folders(self) -> None:
        """And for Orca, on its own: its button comes also if the folders can't be listed."""
        if not self._orca_asked:
            self._ask_orca()
        self._way.ask(folders.LIST_COMMAND, self._got_folders, most=folders.MOST_LISTED)

    def _got_folders(self, answer: process.Answer) -> None:
        if self._stopped:
            return
        if answer.status not in (ssh.FAILED, None):
            self._answered()
        # What find listed is kept only if find itself failed in part. Any other failure, such as
        # ssh's 255 for a lost connection, may have cut the list short.
        partly = answer.status == folders.FIND_PARTLY and answer.output
        if answer.error is not None and not partly:
            self._failed(answer.error)
            return
        self._asking = False
        if self.vm.state is State.RUNNING:
            self._retry_seconds = RETRY_SECONDS
            listing = folders.parse_listing(answer.output)
            changed = listing != self.listing or self.problem is not None
            self.listing, self.problem = listing, None
            if changed:
                self._changed()
            if not self._sessions_known:
                self.refresh()

    def _got_sessions(self, answer: process.Answer) -> None:
        if self._stopped:
            return
        problem = answer.error
        if problem and answer.status in (ssh.FAILED, None):
            self._failed(problem)
            return
        if self.vm.state is not State.RUNNING:
            self._asking = False  # its sessions ended with it
            return
        if self._asked is not self._kept.by:  # another was picked meanwhile
            self._asking = False
            self.refresh()
            return
        self._sessions_known = True
        self._answered()
        sessions = self._asked.parse_sessions(answer.output.decode(errors="replace"))
        self._on_sessions(self.vm, sessions, problem)
        self._ask_folders()

    def _answered(self) -> None:
        """The VM ran what it was asked, however that ended, so it has booted."""
        if self.booting:
            self._booting_since = self.problem = None  # why it didn't answer is over
            self._changed()

    def _failed(self, problem: str) -> None:
        """Tries again later: a VM that was just started needs a while until ssh answers."""
        self._asking = False
        if self.vm.state is not State.RUNNING or self._stopped:
            return
        since = self._booting_since
        if since is not None and time.monotonic() - since > BOOT_SECONDS:
            self._booting_since = None
            self._changed()
        # The folders from before stay: a VM that is busy for a moment still has them. And no
        # change at every try, as the matches are found anew at each one.
        if problem != self.problem:
            self.problem = problem
            self._changed()
        if self.booting:
            self._retry.start(BOOT_RETRY_SECONDS * 1000)
            return
        self._retry.start(self._retry_seconds * 1000)
        self._retry_seconds = min(self._retry_seconds * 2, MOST_RETRY_SECONDS)

    def _start_vm(self) -> None:
        # The button goes away with the focus in it, and then typing wouldn't reach the search.
        self.setFocus()
        self._starting = True
        self._start_problem = None
        self._describe()
        self._way.start(self._started)

    def _started(self, problem: str | None) -> None:
        if self._stopped:
            return
        if problem is not None:
            self._starting = False
            self._start_problem = problem
            self._describe()
        # It worked, so the host's next report puts the row right, even one that says off as
        # before. Unless a report from while virsh started the VM said running, and did already.
        elif self._starting:
            self._just_started = True

    def _shut_down(self) -> None:
        self.setFocus()  # as for the start: the button goes away
        self._asking_down = True
        self._shutting_down = True
        self._shutdown_problem = None
        self._describe()
        self._way.shut_down(self._asked_down)

    def _asked_down(self, problem: str | None) -> None:
        if self._stopped:
            return
        # Again, for a VM that doesn't listen: the user may ask once more.
        self._asking_down = False
        if problem is not None:
            self._shutting_down = False
            self._shutdown_problem = problem
        self._describe()

    def _choose_colour(self) -> None:
        """In Qt's own dialog, not the desktop's: it answers later, and keeps the window going."""
        colour = self._colours.of(self.vm)
        dialog = QColorDialog(QColor(colour or "#ffffff"), self.window())
        dialog.setWindowTitle(f"The colour of {self.vm.label}'s tabs")
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.colorSelected.connect(lambda chosen: self._set_colour(chosen.name()))
        dialog.open()

    def _set_colour(self, colour: str | None) -> None:
        self._keep_colour(lambda: self._colours.set(self.vm, colour))
        self._describe()

    def _keep_colour(self, change: Callable[[], None]) -> None:
        """Makes the change and shows the colour; and if it can't be kept, says why."""
        try:
            change()
            self._colour_problem = None
        except (StateError, OSError) as e:
            self._colour_problem = str(e)
        colour = self._colours.of(self.vm)
        self._colour.setIcon(ring() if colour is None else dot(colour))

    def _changed(self) -> None:
        self._describe()
        self._on_folders()

    def _describe(self) -> None:
        state = self.vm.state
        self.set_title(self.vm.name)
        sign, colour = ICONS[state]
        said = state.value.capitalize()
        self._status.setText(sign)
        self._status.setToolTip(tooltip(said))
        self._status.setAccessibleName(said)
        self._status.setStyleSheet(f"color: {colour};" if colour else "color: palette(mid);")
        self.dim_title(state is not State.RUNNING)
        self._start.setVisible(state is State.OFF and not self._starting)
        off, runs = state is State.OFF, state is State.RUNNING
        self._terminal.setVisible(
            (off and not self._starting) or (runs and not self._shutting_down)
        )
        self._orca.setVisible(runs and self._has_orca and not self._shutting_down)
        self._shutdown.setVisible(state is State.RUNNING and not self._asking_down)
        self._waiting.setVisible(self._starting or self._shutting_down)
        lines: list[str] = []
        if self._starting:
            lines.append("Starting…")
        elif self._shutting_down:
            lines.append("Shutting down…")
        elif state is State.RUNNING:
            lines.append(self._folders_said())
        elif state is State.OTHER:
            lines.append(said)  # ⏸ alone would say paused
        if self._start_problem is not None:
            lines.append(f"It didn't start: {self._start_problem}")
        if self._shutdown_problem is not None:
            lines.append(f"It didn't shut down: {self._shutdown_problem}")
        if self._colour_problem is not None:
            lines.append(f"Its colour is gone once Horda ends: {self._colour_problem}")
        self.set_subtitle("\n".join(lines))

    def _folders_said(self) -> str:
        """What a running VM's row says about its folders, or that the VM boots, and then why it
        doesn't answer yet, as it might never: such as an unknown key."""
        if self.booting:
            return "Booting up…" + (f"\n{self.problem}" if self.problem is not None else "")
        if self.listing is not None:
            count = self.listing.count
            about = f"{count} folder{'s' * (count != 1)}"
            if self.problem is not None:
                about += ", asked again in vain"
        elif self.problem is not None:
            about = "No folders yet"
        else:
            about = "Looking for folders…"
        if self.problem is not None:
            about += f": {self.problem}"
        return about
