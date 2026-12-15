"""The first tab."""

from collections.abc import Callable
from pathlib import Path

from gi.repository import Adw, Gdk, Gtk

from horda import boxes, state
from horda.boxes import VM, Box
from horda.colours import Colours
from horda.folders import Folder
from horda.gpu import Gpu
from horda.guard import Guard
from horda.shell import Session
from horda.terminal_style import TerminalStyle
from horda.ui.box_group import BoxGroup
from horda.ui.folder_list import FolderList
from horda.ui.preferences import Preferences
from horda.ui.recent_group import RecentGroup

WIDTH = 900
"""The most the tab's content takes, in the middle of a wider window: rows wider than that are hard
to read across."""


class ProjectsTab(Gtk.Box):
    """The folders opened last, the boxes and their VMs; as soon as something is typed, the
    matching folders instead. At the bottom, the button that opens the preferences, which change
    `style`.

    `on_open` gets the folder the user picked, `on_sessions` a VM's tmux sessions, see VMRow. Keeps
    the boxes the user adds, and the folders opened last, in the file at `state_path`; raises
    StateError if that file is unusable.
    """

    def __init__(
        self,
        state_path: Path,
        colours: Colours,
        style: TerminalStyle,
        guard: Guard,
        gpu: Gpu,
        on_open: Callable[[Folder], None],
        on_sessions: Callable[[VM, list[Session], str | None], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(self, f"set_margin_{side}")(24)
        self._state_path = state_path
        self._colours = colours
        self._guard = guard
        self._added = state.load(state_path)
        self._groups: list[BoxGroup] = []

        self._search = Gtk.SearchEntry(placeholder_text="Type to find a folder in a running VM")
        self._search.connect("search-changed", lambda _: self._typed())
        self._search.connect("activate", lambda _: self._open_best())
        self._search.connect("stop-search", lambda _: self._stop_search())  # Escape
        # Also while a button has the focus, such as the Start that was just clicked. The focus
        # stays there, so it follows the first letter: then Enter opens the best match.
        self._search.set_key_capture_widget(self)
        self._search.connect(
            "search-started", lambda _: self._search.get_delegate().grab_focus_without_selecting()
        )
        # Escape in the matches too, which the search doesn't see.
        escape = Gtk.EventControllerKey()
        escape.connect(
            "key-pressed", lambda _, key, code, held: key == Gdk.KEY_Escape and self._stop_search()
        )
        self.add_controller(escape)
        self._problems = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"])
        self._folders = FolderList(colours, self._open)
        self._recent = RecentGroup(state_path, colours, self._open, self._forget)
        self._on_open = on_open
        self._on_sessions = on_sessions

        self._boxes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self._new_box = Adw.EntryRow(
            title="Add a box: the hostname of a machine with VMs", show_apply_button=True
        )
        self._new_box.connect("apply", lambda _: self._add_box())
        self._new_box_problem = Gtk.Label(
            wrap=True, xalign=0, visible=False, margin_top=6, css_classes=["error"]
        )
        add = Adw.PreferencesGroup()
        add.add(self._new_box)
        add.add(self._new_box_problem)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        page.append(self._recent)
        page.append(self._boxes)
        page.append(add)

        # Each part on its own, so that the lists scroll from anywhere across the window.
        self._pages = Gtk.Stack(vexpand=True)
        self._pages.add_named(Gtk.ScrolledWindow(child=_clamped(page)), "boxes")
        self._pages.add_named(Gtk.ScrolledWindow(child=_clamped(self._folders)), "folders")
        preferences = Gtk.Button(
            child=Adw.ButtonContent(icon_name="emblem-system-symbolic", label="Preferences"),
            halign=Gtk.Align.CENTER,
        )
        preferences.connect("clicked", lambda _: Preferences(style, guard, gpu).present(self))
        self.append(_clamped(self._search))
        self.append(_clamped(self._problems))
        self.append(self._pages)
        self.append(preferences)

        # Coming back from another tab, the tab view then gives the focus back to where it was,
        # unless Alt+0 brought the user here, see focus_search.
        self.connect("map", lambda _: self._search.grab_focus())

        for box in [boxes.LOCAL] * boxes.has_virsh() + self._added:
            self._show_box(box)

    def focus_search(self) -> None:
        """Wherever the focus was in this tab: typing then finds a folder, and Enter opens it."""
        self._search.grab_focus()

    def paint(self, vm: VM) -> None:
        """Gives the VM's folders its colour, which the user changed."""
        self._recent.paint(vm)
        self._folders.paint(vm)

    def _show_box(self, box: Box) -> None:
        group = BoxGroup(
            box,
            self._colours,
            self._guard,
            self._folders_changed,
            self._remove_box,
            self._on_sessions,
        )
        self._groups.append(group)
        self._boxes.append(group)
        self._folders_changed()  # its folders are to come

    def _add_box(self) -> None:
        problem = ""
        try:
            box = boxes.at(self._new_box.get_text())
            if box in self._added:
                raise ValueError(f"{box.name} is in the list already")
            state.save(self._state_path, [*self._added, box])
        except (ValueError, OSError) as e:
            problem = str(e)
        else:
            self._added.append(box)
            self._show_box(box)
            self._new_box.set_text("")
            self._search.grab_focus()
        self._new_box_problem.set_label(problem)
        self._new_box_problem.set_visible(bool(problem))

    def _remove_box(self, group: BoxGroup) -> None:
        left = [box for box in self._added if box != group.box]
        state.save(self._state_path, left)
        self._added = left
        self._groups.remove(group)
        self._boxes.remove(group)
        self._search.grab_focus()
        self._folders_changed()

    def _typed(self) -> None:
        typed = self._search.get_text().strip()
        if typed and self._pages.get_visible_child_name() == "boxes":
            # There may be new folders since the last time.
            for group in self._groups:
                group.refresh()
        self._folders.set_typed(typed)
        self._pages.set_visible_child_name("folders" if typed else "boxes")
        self._show_problems()

    def _stop_search(self) -> bool:
        """Back to the boxes, with the focus in the search. False if there was no search."""
        if not self._search.get_text():
            return False
        self._search.set_text("")
        self._search.grab_focus()
        return True

    def _open_best(self) -> None:
        self._typed()  # "search-changed" comes a moment late, and Enter may be faster
        self._folders.open_best()

    def _open(self, folder: Folder) -> None:
        self._search.set_text("")
        # The tab view gives the focus back to where it was, and that has to be the search, also
        # if the folder was a recent one: in a row, Enter would open it again, not search.
        self._search.grab_focus()
        self._on_open(folder)
        self._recent.opened(folder)
        self._folders.set_recent(self._recent.shown)

    def _forget(self, folder: Folder) -> None:
        self._recent.forget(folder)
        self._folders.set_recent(self._recent.shown)
        if not self._recent.shown:
            # The focus may have been in the last row, and letters reach the search only from
            # inside the tab.
            self._search.grab_focus()

    def _folders_changed(self) -> None:
        listings = {vm: found for group in self._groups for vm, found in group.listings.items()}
        self._recent.set_vms((vm for group in self._groups for vm in group.vms), listings)
        self._folders.set_recent(self._recent.shown)
        self._folders.set_listings(listings, any(group.looking for group in self._groups))
        self._show_problems()

    def _show_problems(self) -> None:
        """Next to the matches, what may be missing from them; the boxes say it themselves."""
        problems = [problem for group in self._groups for problem in group.problems]
        self._problems.set_label("\n".join(problems))
        searching = self._pages.get_visible_child_name() == "folders"
        self._problems.set_visible(searching and bool(problems))


def _clamped(widget: Gtk.Widget) -> Adw.Clamp:
    return Adw.Clamp(child=widget, maximum_size=WIDTH, tightening_threshold=WIDTH)
