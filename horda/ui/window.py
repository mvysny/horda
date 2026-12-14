"""Horda's only window."""

from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit

from horda import state
from horda.boxes import VM
from horda.code_server import CodeServer, local_port
from horda.colours import Colours
from horda.folders import Folder
from horda.state import StateError
from horda.ui.code_tab import CodeTab, browser_session
from horda.ui.dot import dot
from horda.ui.projects_tab import ProjectsTab
from horda.ui.terminal_tab import TerminalTab

DIGIT_KEYS = range(10, 19)
"""The keys 1 to 9 by their place, whatever the layout: Linux's key codes plus 8, as in X."""


class Window(Adw.ApplicationWindow):
    """A tab bar that starts with the projects, or what is wrong if the saved state is unusable.

    A folder's tab, and a terminal's, has the colour of its VM.
    """

    def __init__(self, app: Adw.Application, state_path: Path) -> None:
        super().__init__(application=app, title="Horda", default_width=1280, default_height=800)
        self._state_path = state_path
        self._vms: dict[str, tuple[CodeServer, WebKit.NetworkSession]] = {}
        # Without its own keys, such as Ctrl+Tab and Ctrl+Home: they belong to code-server, and
        # _pressed has those Horda wants. See R_gtk_keys.
        self._tabs = Adw.TabView(shortcuts=Adw.TabViewShortcuts.NONE)
        frame = Adw.ToolbarView()
        frame.add_top_bar(Adw.HeaderBar())
        self.set_content(frame)
        try:
            self._colours = Colours(state_path, self._paint)
            projects = ProjectsTab(state_path, self._colours, self._open)
        except StateError as e:
            # Never start without the boxes: adding one would then overwrite the file.
            problem = GLib.markup_escape_text(f"{e}\nRepair the file or delete it.")
            frame.set_content(Adw.StatusPage(title="Which boxes were there?", description=problem))
            return
        # Pinned: always the first tab, and it can't be closed.
        page = self._tabs.append_pinned(projects)
        page.set_title("Projects")
        page.set_icon(Gio.ThemedIcon.new("view-list-symbolic"))
        frame.add_top_bar(Adw.TabBar(view=self._tabs, autohide=False))
        frame.set_content(self._tabs)
        # Before the page in a tab gets the key, or code-server would keep it, see
        # R_webkit_code_server.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _, key, code, held: self._pressed(key, code, held))
        self.add_controller(keys)
        self.connect("move-focus", lambda *_: self._keep_focus_in_page())

    def _keep_focus_in_page(self) -> None:
        """Ctrl+Tab and Ctrl+Shift+Tab reach the page, and then WebKit moves the focus out of it
        all the same: the page would get no more keys. See R_gtk_keys."""
        focus = self.get_focus()
        if isinstance(focus, WebKit.WebView) and focus.get_mapped():
            self.stop_emission_by_name("move-focus")

    def _open(self, folder: Folder) -> None:
        """Shows the folder's tab, and makes it first if there is none."""
        for page in self._tabs.get_pages():
            tab = page.get_child()
            if isinstance(tab, CodeTab) and tab.folder == folder:
                self._tabs.set_selected_page(page)
                return
        vm = folder.vm
        problem = None
        if vm.id not in self._vms:
            cache = Path(GLib.get_user_cache_dir()) / "horda" / "web" / vm.id
            session = browser_session(self._state_path.parent / "web" / vm.id, cache)
            port, problem = self._port(vm)
            self._vms[vm.id] = CodeServer(vm, port), session
        tab = CodeTab(folder, *self._vms[vm.id])
        if problem is not None:
            tab.warn(problem)
        page = self._tabs.append(tab)
        page.set_title(f"{folder.name} · {vm.name}")
        page.set_tooltip(GLib.markup_escape_text(f"{vm.label} · ~/{folder.path}"))
        self._paint(vm)
        self._tabs.set_selected_page(page)

    def _paint(self, vm: VM) -> None:
        """Gives the VM's tabs its colour, as a dot in front of the title."""
        colour = self._colours.of(vm)
        for page in self._tabs.get_pages():
            shows = _vm_of(page.get_child())
            if shows is not None and shows.id == vm.id:
                page.set_icon(None if colour is None else dot(colour))

    def _port(self, vm: VM) -> tuple[int, str | None]:
        """The VM's port, as it got it the first time, see local_port; and if it can't be kept,
        why."""
        given: dict[str, int] = {}
        try:
            given = state.ports(self._state_path)
            if vm.id not in given:
                given[vm.id] = local_port(vm, given.values())
                state.save_ports(self._state_path, given)
            return given[vm.id], None
        except (StateError, OSError) as e:
            problem = (
                f"Horda can't keep the port of {vm.label}, so its page may lose its layout: {e}"
            )
            return given.get(vm.id) or local_port(vm, given.values()), problem

    def _open_terminal(self) -> None:
        """In the VM of the tab that is shown, right after it. Not from the projects: no VM."""
        shown = self._tabs.get_selected_page()
        vm = _vm_of(shown.get_child())
        if vm is None:
            return
        page = self._tabs.insert(TerminalTab(vm), self._tabs.get_page_position(shown) + 1)
        page.set_title(f"~ · {vm.name}")
        page.set_tooltip(GLib.markup_escape_text(f"{vm.label} · ~"))
        self._paint(vm)
        self._tabs.set_selected_page(page)

    def _pressed(self, key: int, code: int, held: Gdk.ModifierType) -> bool:
        """Alt+1 to Alt+9 and Alt+arrows change the tab, Alt+T opens a terminal.

        A digit by the key's place: on a French, Czech or Slovak keyboard, the key 1 types `&` or
        `+`, and the digit needs Shift. See R_gtk_keys.
        """
        if held & Gtk.accelerator_get_default_mod_mask() != Gdk.ModifierType.ALT_MASK:
            return False
        if key == Gdk.KEY_Left:
            self._tabs.select_previous_page()
        elif key == Gdk.KEY_Right:
            self._tabs.select_next_page()
        elif code in DIGIT_KEYS:
            nth = DIGIT_KEYS.index(code)
            if nth < self._tabs.get_n_pages():
                self._tabs.set_selected_page(self._tabs.get_nth_page(nth))
        elif Gdk.keyval_to_lower(key) == Gdk.KEY_t:
            self._open_terminal()
        else:
            return False
        return True


def _vm_of(tab: Gtk.Widget) -> VM | None:
    """The VM whose folder or shell a tab shows; None for the projects."""
    if isinstance(tab, CodeTab):
        vm: VM = tab.folder.vm
        return vm
    if isinstance(tab, TerminalTab):
        return tab.vm
    return None
