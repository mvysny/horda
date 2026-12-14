"""One VM in its box's list."""

from collections.abc import Callable
from functools import partial

from gi.repository import Adw, GLib, Gtk

from horda import boxes, folders, process, ssh
from horda.boxes import VM, State

RETRY_SECONDS = 2
"""How soon to ask again a VM that didn't answer; each further time waits twice as long."""
MOST_RETRY_SECONDS = 60


class VMRow(Adw.ActionRow):
    """What the VM is doing, and a button to start it. While it runs, the row knows its folders.

    `on_folders` is called whenever `listing` or `problem` changed.
    """

    def __init__(self, vm: VM, on_folders: Callable[[], None]) -> None:
        # Without use_markup=False, a VM called "<b>" would be read as markup.
        # Selectable, because it may say what to type in a terminal.
        super().__init__(use_markup=False, subtitle_selectable=True)
        self.vm = vm
        self.listing: bytes | None = None
        """What folders.LIST_COMMAND printed, or None as long as the VM hasn't answered."""
        self.problem: str | None = None
        """Why the VM didn't answer, if it didn't."""
        self._on_folders = on_folders
        self._asking = False
        self._retry_seconds = RETRY_SECONDS
        self._just_started = False
        """virsh started the VM and the box hasn't reported since. Its next report is shown even
        if the VM is as it was: off, if it ended before that report."""
        self._start = Gtk.Button(label="Start", valign=Gtk.Align.CENTER)
        self._start.connect("clicked", lambda _: self._start_vm())
        self.add_suffix(self._start)
        self._describe()
        self.refresh()

    def update(self, vm: VM) -> None:
        """Takes the same VM in its present state."""
        if vm == self.vm and not self._just_started:
            return
        self._just_started = False
        self.vm = vm
        self._start.set_sensitive(True)
        self.listing = self.problem = None
        self._retry_seconds = RETRY_SECONDS
        self._changed()
        self.refresh()

    @property
    def looking(self) -> bool:
        """Whether the VM runs and hasn't answered yet, so its folders are still to come."""
        return self.vm.state is State.RUNNING and self.listing is None and self.problem is None

    def refresh(self) -> None:
        """Asks a running VM for its folders; the old ones stay, also if it doesn't answer."""
        if self.vm.state is not State.RUNNING or self._asking:
            return
        self._asking = True
        ssh.locate(self.vm, self._located, self._failed)

    def _located(self, address: str) -> None:
        command = ssh.in_vm(self.vm, address, folders.LIST_COMMAND)
        process.ask(command, partial(self._got_folders, address), most=folders.MOST_LISTED)

    def _got_folders(self, address: str, answer: process.Answer) -> None:
        # What find listed is kept only if find itself failed in part. Any other failure, such as
        # ssh's 255 for a lost connection, may have cut the list short.
        partly = answer.status == folders.FIND_PARTLY and answer.output
        if answer.error is not None and not partly:
            self._failed(ssh.advice_for_vm(self.vm, address, answer.error))
            return
        self._asking = False
        if self.vm.state is State.RUNNING:
            self._retry_seconds = RETRY_SECONDS
            changed = answer.output != self.listing or self.problem is not None
            self.listing, self.problem = answer.output, None
            if changed:
                self._changed()

    def _failed(self, problem: str) -> None:
        """Tries again later: a VM that was just started needs a while until ssh answers."""
        self._asking = False
        if self.vm.state is not State.RUNNING:
            return
        # The folders from before stay: a VM that is busy for a moment still has them. And no
        # change at every try, as the matches are found anew at each one.
        if problem != self.problem:
            self.problem = problem
            self._changed()
        GLib.timeout_add_seconds(self._retry_seconds, self._retry)
        self._retry_seconds = min(self._retry_seconds * 2, MOST_RETRY_SECONDS)

    def _retry(self) -> bool:
        window = self.get_root()
        # Unless the VM is gone from the list, or the window was closed.
        if window is not None and window.get_realized() and self.problem is not None:
            self.refresh()
        return False  # once; the next failure asks for another time

    def _start_vm(self) -> None:
        # The button goes away with the focus in it, and then typing wouldn't reach the search.
        self.grab_focus()
        self._start.set_sensitive(False)
        self.set_subtitle("starting…")
        process.ask(ssh.on_box(self.vm.box, boxes.start_command(self.vm)), self._started)

    def _started(self, answer: process.Answer) -> None:
        if answer.error is not None:
            self._start.set_sensitive(True)
            self.set_subtitle(f"didn't start: {answer.error}")
        # It worked, so the box's next report puts the row right, even one that says off as
        # before. Unless a report from while virsh started the VM said running, and did already.
        elif not self._start.get_sensitive():
            self._just_started = True

    def _changed(self) -> None:
        self._describe()
        self._on_folders()

    def _describe(self) -> None:
        self.set_title(self.vm.name)
        self._start.set_visible(self.vm.state is State.OFF)
        about = self.vm.state.value
        if self.vm.state is State.RUNNING:
            if self.listing is not None:
                count = self.listing.count(b"\0")
                about += f" · {count} folder{'s' * (count != 1)}"
                if self.problem is not None:
                    about += ", asked again in vain"
            elif self.problem is not None:
                about += " · no folders yet"
            else:
                about += " · looking for folders…"
            if self.problem is not None:
                about += f": {self.problem}"
        self.set_subtitle(about)
