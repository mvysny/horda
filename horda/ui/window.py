"""Horda's only window."""

from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit

from horda.code_server import CodeServer
from horda.folders import Folder
from horda.state import StateError
from horda.ui.code_tab import CodeTab, browser_session
from horda.ui.projects_tab import ProjectsTab


class Window(Adw.ApplicationWindow):
    """A tab bar that starts with the projects, or what is wrong if the saved state is unusable."""

    def __init__(self, app: Adw.Application, state_path: Path) -> None:
        super().__init__(application=app, title="Horda", default_width=1280, default_height=800)
        self._state_path = state_path
        self._vms: dict[str, tuple[CodeServer, WebKit.NetworkSession]] = {}
        self._tabs = Adw.TabView()
        frame = Adw.ToolbarView()
        frame.add_top_bar(Adw.HeaderBar())
        self.set_content(frame)
        try:
            projects = ProjectsTab(state_path, self._open)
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
        keys.connect("key-pressed", lambda _, key, code, held: self._switch(key, held))
        self.add_controller(keys)

    def _open(self, folder: Folder) -> None:
        """Shows the folder's tab, and makes it first if there is none."""
        for page in self._tabs.get_pages():
            tab = page.get_child()
            if isinstance(tab, CodeTab) and tab.folder == folder:
                self._tabs.set_selected_page(page)
                return
        vm = folder.vm
        if vm.uuid not in self._vms:
            cache = Path(GLib.get_user_cache_dir()) / "horda" / "web" / vm.uuid
            session = browser_session(self._state_path.parent / "web" / vm.uuid, cache)
            self._vms[vm.uuid] = CodeServer(vm), session
        page = self._tabs.append(CodeTab(folder, *self._vms[vm.uuid]))
        page.set_title(f"{folder.name} · {vm.name}")
        page.set_tooltip(GLib.markup_escape_text(f"{vm.label} · ~/{folder.path}"))
        self._tabs.set_selected_page(page)

    def _switch(self, key: int, held: Gdk.ModifierType) -> bool:
        """Alt+1 to Alt+9 and Alt+arrows change the tab."""
        if held & Gtk.accelerator_get_default_mod_mask() != Gdk.ModifierType.ALT_MASK:
            return False
        if key == Gdk.KEY_Left:
            self._tabs.select_previous_page()
        elif key == Gdk.KEY_Right:
            self._tabs.select_next_page()
        elif Gdk.KEY_1 <= key <= Gdk.KEY_9:
            if key - Gdk.KEY_1 < self._tabs.get_n_pages():
                self._tabs.set_selected_page(self._tabs.get_nth_page(key - Gdk.KEY_1))
        else:
            return False
        return True
