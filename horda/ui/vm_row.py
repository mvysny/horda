"""One VM in its box's list."""

from collections.abc import Callable
from functools import partial

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from horda import boxes, folders, process, shell, ssh
from horda.boxes import VM, State
from horda.colours import Colours
from horda.guard import Guard
from horda.state import StateError
from horda.ui.dot import dot, ring

RETRY_SECONDS = 2
"""How soon to ask again a VM that didn't answer; each further time waits twice as long."""
MOST_RETRY_SECONDS = 60
PULSE_MILLISECONDS = 100


class VMRow(Adw.ActionRow):
    """What the VM is doing, buttons to start it and to shut it down, and its colour, which the
    user may change. While it runs, the row knows its folders, if `guard` lets Horda connect.

    `on_folders` is called whenever `listing` or `problem` changed. `on_sessions` gets the VM's
    tmux sessions, and what tmux complained about, once: when it first answered.
    """

    def __init__(
        self,
        vm: VM,
        colours: Colours,
        guard: Guard,
        on_folders: Callable[[], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
    ) -> None:
        # Without use_markup=False, a VM called "<b>" would be read as markup.
        # Selectable, because it may say what to type in a terminal.
        super().__init__(use_markup=False, subtitle_selectable=True)
        self.vm = vm
        self._guard = guard
        self.listing: folders.Listing | None = None
        """The VM's folders, or None as long as it hasn't answered."""
        self.problem: str | None = None
        """Why the VM didn't answer, if it didn't."""
        self._on_folders = on_folders
        self._on_sessions = on_sessions
        self._sessions_asked = False
        self._asking = False
        self._retry_seconds = RETRY_SECONDS
        self._just_started = False
        """virsh started the VM and the box hasn't reported since. Its next report is shown even
        if the VM is as it was: off, if it ended before that report."""
        self._shutting_down = False
        """The VM was asked to shut down, and the box hasn't reported it off since."""
        self._shutdown_problem: str | None = None
        """Why virsh didn't ask the VM to shut down, until the VM changes."""
        # Their tooltips name the VM, see _describe.
        self._start = Gtk.Button(
            icon_name="media-playback-start-symbolic",
            valign=Gtk.Align.CENTER,
            css_classes=["flat", "success"],
        )
        self._start.connect("clicked", lambda _: self._start_vm())
        self._waiting = _Pulsing(valign=Gtk.Align.CENTER, width_request=60)
        self._shutdown = Gtk.Button(
            icon_name="media-playback-stop-symbolic",
            valign=Gtk.Align.CENTER,
            css_classes=["flat", "error"],
        )
        self._shutdown.connect("clicked", lambda _: self._shut_down())
        for suffix in (self._start, self._waiting, self._shutdown):
            self.add_suffix(suffix)

        self._colours = colours
        self._colour_problem: str | None = None
        menu = Gio.Menu()
        menu.append("Pick a colour automatically", "colour.another")
        menu.append("Choose a colour…", "colour.choose")
        menu.append("No colour", "colour.none")
        # A text, not markup.
        tooltip = f"The colour of {vm.name}'s tabs"
        self._dot = Gtk.Image(pixel_size=16)
        self._colour = Gtk.MenuButton(
            child=self._dot,
            menu_model=menu,
            tooltip_text=tooltip,
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        actions = Gio.SimpleActionGroup()
        for name, act in (
            ("another", lambda: self._set_colour(colours.another(self.vm))),
            ("choose", self._choose_colour),
            ("none", lambda: self._set_colour(None)),
        ):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", lambda *_, act=act: act())
            actions.add_action(action)
        self._colour.insert_action_group("colour", actions)
        self.add_prefix(self._colour)
        self._keep_colour(lambda: colours.give(vm))

        self._describe()
        self.refresh()

    def update(self, vm: VM) -> None:
        """Takes the same VM in its present state."""
        if vm == self.vm and not self._just_started:
            return
        self._just_started = False
        self.vm = vm
        self._start.set_sensitive(True)
        # Not when it is shutting down, which may be a state of its own for a moment.
        self._shutting_down = self._shutting_down and vm.state is not State.OFF
        self._shutdown_problem = None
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
        ssh.locate(self.vm, self._guard.only_clean, self._located, self._failed)

    def _located(self, route: ssh.Route) -> None:
        command = ssh.in_vm(self.vm, route, folders.LIST_COMMAND)
        process.ask(command, partial(self._got_folders, route), most=folders.MOST_LISTED)

    def _got_folders(self, route: ssh.Route, answer: process.Answer) -> None:
        # What find listed is kept only if find itself failed in part. Any other failure, such as
        # ssh's 255 for a lost connection, may have cut the list short.
        partly = answer.status == folders.FIND_PARTLY and answer.output
        if answer.error is not None and not partly:
            self._failed(ssh.advice_for_vm(self.vm, route, answer.error))
            return
        self._asking = False
        if self.vm.state is State.RUNNING and not self._sessions_asked:
            self._sessions_asked = True
            command = ssh.in_vm(self.vm, route, ssh.in_sh(shell.LIST_COMMAND))
            process.ask(command, partial(self._got_sessions, route))
        if self.vm.state is State.RUNNING:
            self._retry_seconds = RETRY_SECONDS
            listing = folders.parse_listing(answer.output)
            changed = listing != self.listing or self.problem is not None
            self.listing, self.problem = listing, None
            if changed:
                self._changed()

    def _got_sessions(self, route: ssh.Route, answer: process.Answer) -> None:
        problem = answer.error and ssh.advice_for_vm(self.vm, route, answer.error)
        if problem and answer.status in (ssh.FAILED, None):
            # Asked again with the folders, as for a VM that doesn't answer for a moment.
            self._sessions_asked = False
            self._failed(problem)
            return
        sessions = shell.parse_sessions(answer.output.decode(errors="replace"))
        self._on_sessions(self.vm, sessions, problem)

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

    def _shut_down(self) -> None:
        self.grab_focus()  # as for the start: the button may go away
        self._shutdown.set_sensitive(False)
        self._shutting_down = True
        self._shutdown_problem = None
        self._describe()
        process.ask(ssh.on_box(self.vm.box, boxes.shutdown_command(self.vm)), self._asked_down)

    def _asked_down(self, answer: process.Answer) -> None:
        # Again, for a VM that doesn't listen: the user may ask once more.
        self._shutdown.set_sensitive(True)
        if answer.error is not None:
            self._shutting_down = False
            self._shutdown_problem = answer.error
            self._describe()

    def _choose_colour(self) -> None:
        dialog = Gtk.ColorDialog(title=f"The colour of {self.vm.label}'s tabs", with_alpha=False)
        initial = None
        if (colour := self._colours.of(self.vm)) is not None:
            initial = Gdk.RGBA()
            initial.parse(colour)
        dialog.choose_rgba(self.get_root(), initial, None, self._chosen)

    def _chosen(self, dialog: Gtk.ColorDialog, result: Gio.AsyncResult) -> None:
        try:
            rgba = dialog.choose_rgba_finish(result)
        except GLib.Error as e:
            if e.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                return  # the user changed their mind
            raise
        channels = (rgba.red, rgba.green, rgba.blue)
        self._set_colour("#" + "".join(f"{round(channel * 255):02x}" for channel in channels))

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
        self._dot.set_from_paintable(ring() if colour is None else dot(colour))

    def _changed(self) -> None:
        self._describe()
        self._on_folders()

    def _describe(self) -> None:
        self.set_title(self.vm.name)
        self._start.set_visible(self.vm.state is State.OFF)
        self._waiting.set_visible(self._shutting_down)
        self._shutdown.set_visible(self.vm.state is State.RUNNING)
        # Texts, not markup.
        self._start.set_tooltip_text(f"Start {self.vm.name}")
        self._shutdown.set_tooltip_text(f"Shut {self.vm.name} down")
        about = self.vm.state.value
        if self._shutting_down:
            about = "shutting down…"
        elif self.vm.state is State.RUNNING:
            if self.listing is not None:
                count = self.listing.count
                about += f" · {count} folder{'s' * (count != 1)}"
                if self.problem is not None:
                    about += ", asked again in vain"
            elif self.problem is not None:
                about += " · no folders yet"
            else:
                about += " · looking for folders…"
            if self.problem is not None:
                about += f": {self.problem}"
        if self._shutdown_problem is not None:
            about += f"\nIt didn't shut down: {self._shutdown_problem}"
        if self._colour_problem is not None:
            about += f"\nIts colour is gone once Horda ends: {self._colour_problem}"
        self.set_subtitle(about)


class _Pulsing(Gtk.ProgressBar):
    """A bar that says something is under way, but not how far it got: it pulses while it is on
    the screen."""

    def __init__(self, **properties: object) -> None:
        super().__init__(visible=False, **properties)
        self._timer = 0
        self.connect("map", lambda _: self._go())

    def _go(self) -> None:
        if not self._timer:  # still there, if it was gone and back within a pulse
            self._timer = GLib.timeout_add(PULSE_MILLISECONDS, self._pulse)

    def _pulse(self) -> bool:
        if not self.get_mapped():
            self._timer = 0
            return False
        self.pulse()
        return True
