"""Horda's only window."""

from dataclasses import replace
from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit

from horda import desktop_entry, state
from horda.boxes import VM, State
from horda.code_server import CodeServer, local_port
from horda.colours import Colours
from horda.folders import Folder
from horda.gpu import Gpu
from horda.guard import Guard
from horda.master import Master
from horda.shell import MOST_SESSIONS, Session
from horda.state import StateError
from horda.terminal_style import TerminalStyle
from horda.ui.action_menu import Action, ActionMenu, Run
from horda.ui.code_tab import CodeTab, browser_session
from horda.ui.preferences import Preferences
from horda.ui.projects_tab import ProjectsTab
from horda.ui.terminal_tab import TerminalTab
from horda.ui.title_bar import TitleBar

DIGIT_KEYS = range(10, 19)
"""The keys 1 to 9 by their place, whatever the layout: Linux's key codes plus 8, as in X."""

ZERO_KEY = 19
"""The key 0 by its place, after the 9."""

HOME_KEYS = (Gdk.KEY_Home, Gdk.KEY_KP_Home)
PREVIOUS_KEYS = (Gdk.KEY_Page_Up, Gdk.KEY_KP_Page_Up)
NEXT_KEYS = (Gdk.KEY_Page_Down, Gdk.KEY_KP_Page_Down)

ZOOM_IN = (Gdk.KEY_equal, Gdk.KEY_plus, Gdk.KEY_KP_Add)
ZOOM_OUT = (Gdk.KEY_minus, Gdk.KEY_KP_Subtract)

ZOOMS = (0.5, 0.67, 0.8, 0.9, 1.0, 1.1, 1.2, 1.33, 1.5, 1.7, 2.0, 2.4, 3.0)
"""How far Ctrl+= and Ctrl+- zoom the pages, step by step, as browsers do."""

TERMINAL_ICON = Gio.ThemedIcon.new("utilities-terminal-symbolic")
"""Adwaita's only terminal icon, among its legacy ones, which version 51 still has."""

LAZYGIT_ICON = Gio.FileIcon.new(
    Gio.File.new_for_path(str(Path(__file__).parent / "lazygit-symbolic.svg"))
)
"""Horda's own, as Adwaita has none for git; symbolic by its file's name, so GTK recolours it."""


class Window(Adw.ApplicationWindow):
    """Tabs in the title bar, the projects first; or what is wrong if the saved state is unusable.

    A tab is titled with its folder's own name, and tinted with the colour of its VM; a terminal's
    has a terminal's icon, and lazygit's a branch. Every page and every terminal is zoomed as far as
    the others, and every terminal has the theme and the font of the preferences.
    """

    def __init__(self, app: Adw.Application, state_path: Path) -> None:
        super().__init__(application=app, title="Horda", default_width=1280, default_height=800)
        self._state_path = state_path
        self._vms: dict[str, tuple[CodeServer, WebKit.NetworkSession]] = {}
        self._masters: dict[str, Master] = {}
        """The connection that each VM's terminals share, by the VM's id."""
        # Without its own keys, such as Ctrl+Tab and Ctrl+Home: they belong to code-server, and
        # _pressed has those Horda wants. See R_gtk_keys.
        self._tabs = Adw.TabView(shortcuts=Adw.TabViewShortcuts.NONE)
        self._menu: ActionMenu | None = None
        """Alt+A's, while it is open."""
        frame = Adw.ToolbarView()
        self._title_bar = TitleBar(self._tabs, self._show_menu)
        frame.add_top_bar(self._title_bar)
        self.set_content(frame)
        try:
            self._zoom = state.zoom(state_path)
            self._style = TerminalStyle(state_path, self._restyle)
            self._colours = Colours(state_path, self._paint)
            self._guard = Guard(state_path)
            self._gpu = Gpu(state_path)
            self._projects = ProjectsTab(
                state_path,
                self._colours,
                self._style,
                self._guard,
                self._gpu,
                self._open,
                self._found,
            )
        except StateError as e:
            # Never start without the boxes: adding one would then overwrite the file.
            problem = GLib.markup_escape_text(f"{e}\nRepair the file or delete it.")
            frame.set_content(Adw.StatusPage(title="Which boxes were there?", description=problem))
            return
        # Pinned: always the first tab, and it can't be closed.
        page = self._tabs.append_pinned(self._projects)
        page.set_title("Projects")
        page.set_icon(Gio.ThemedIcon.new("view-list-symbolic"))
        self._toasts = Adw.ToastOverlay(child=self._tabs)
        self._toast: Adw.Toast | None = None
        frame.set_content(self._toasts)
        # Before the window is shown, which is when GNOME looks for its entry.
        try:
            desktop_entry.write(app.get_application_id())
        except OSError as e:
            said = f"GNOME shows no icon for Horda, as its desktop entry can't be written: {e}"
            self._toasts.add_toast(Adw.Toast(title=said, use_markup=False, timeout=0))
        # Before the page in a tab gets the key, or code-server would keep it, see
        # R_webkit_code_server.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _, key, code, held: self._pressed(key, code, held))
        self.add_controller(keys)
        self.connect("move-focus", lambda *_: self._keep_focus_in_page())
        self._tabs.connect("close-page", lambda _, page: self._closing(page))

    def _keep_focus_in_page(self) -> None:
        """Ctrl+Tab and Ctrl+Shift+Tab reach the page, and then WebKit moves the focus out of it
        all the same: the page would get no more keys. See R_gtk_keys."""
        focus = self.get_focus()
        if isinstance(focus, WebKit.WebView) and focus.get_mapped():
            self.stop_emission_by_name("move-focus")

    def _closing(self, page: Adw.TabPage) -> bool:
        """A terminal's tab closes once its session has ended; any other at once."""
        tab = page.get_child()
        if not isinstance(tab, TerminalTab):
            return False
        tab.end(lambda closes: self._tabs.close_page_finish(page, closes))
        return True

    def _open(self, folder: Folder, position: int | None = None) -> None:
        """Shows the folder's tab, and makes it first if there is none: at the end, or at
        `position`."""
        for page in self._tabs.get_pages():
            tab = page.get_child()
            if isinstance(tab, CodeTab) and tab.shows(folder):
                self._tabs.set_selected_page(page)
                return
        vm = folder.vm
        problem = None
        if vm.id not in self._vms:
            cache = Path(GLib.get_user_cache_dir()) / "horda" / "web" / vm.id
            session = browser_session(self._state_path.parent / "web" / vm.id, cache)
            port, problem = self._port(vm)
            self._vms[vm.id] = CodeServer(vm, port, self._guard), session
        # Resolved when the page opens a folder: `tab` is there by then.
        tab = CodeTab(
            folder,
            *self._vms[vm.id],
            lambda opened: self._open_after(tab, opened),
            gpu=self._gpu.used,
        )
        tab.zoom(self._zoom)
        if problem is not None:
            tab.warn(problem)
        page = self._tabs.append(tab) if position is None else self._tabs.insert(tab, position)
        page.set_title(folder.name)
        page.set_tooltip(GLib.markup_escape_text(f"{vm.label} · ~/{folder.path}"))
        self._paint(vm)
        self._tabs.set_selected_page(page)

    def _open_after(self, tab: CodeTab, folder: Folder) -> None:
        """A folder that the page in `tab` opened, as code-server's new window, such as a
        worktree's: right after `tab`, as a browser puts a link's."""
        self._open(folder, self._tabs.get_page_position(self._tabs.get_page(tab)) + 1)

    def _paint(self, vm: VM) -> None:
        """Tints the VM's tabs with its colour, and its folders' pills in Projects."""
        self._projects.paint(vm)
        colour = self._colours.of(vm)
        for page in self._tabs.get_pages():
            shows = _vm_of(page.get_child())
            if shows is not None and shows.id == vm.id:
                self._title_bar.paint(page, colour)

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

    def _open_terminal(self, lazygit: bool = False) -> None:
        """In the VM and the folder of the tab that is shown, right after it; from a terminal,
        where its shell is now. Not from the projects: no VM. With `lazygit`, lazygit runs there
        rather than a shell.
        """
        shown = self._tabs.get_selected_page()
        tab = shown.get_child()
        if isinstance(tab, CodeTab):
            terminal = TerminalTab(
                tab.folder.vm, tab.shown_folder(), self._master(tab.folder.vm), lazygit=lazygit
            )
        elif isinstance(tab, TerminalTab):
            terminal = TerminalTab(
                tab.vm, tab.folder, self._master(tab.vm), follow=tab.mark, lazygit=lazygit
            )
        else:
            return
        page = self._add_terminal(terminal, self._tabs.get_page_position(shown) + 1)
        self._tabs.set_selected_page(page)

    def _open_lazygit(self) -> None:
        """Alt+A's G alone: no key of its own, see D_lazygit."""
        self._open_terminal(lazygit=True)

    def _open_code(self) -> None:
        """From a terminal, shows the code-server of the folder it started in, as after its tab was
        closed; opens it right after the terminal if it has no tab."""
        shown = self._tabs.get_selected_page()
        tab = shown.get_child()
        if not isinstance(tab, TerminalTab):
            return
        if tab.folder.startswith("/"):
            said = f"code-server opens folders in the home of {tab.vm.label} only, not {tab.where}"
            self._toasts.add_toast(Adw.Toast(title=said, use_markup=False))
            return
        # It runs, as the session is there. The terminal may have its VM from a folder's tab that
        # started it, and so as it was then, off: a new tab would start it again.
        vm = replace(tab.vm, state=State.RUNNING)
        self._open(Folder(vm, tab.folder), self._tabs.get_page_position(shown) + 1)

    def _close_shown(self) -> None:
        """As its close button does: a terminal asks first if something other than its shell runs.
        Never Projects."""
        shown = self._tabs.get_selected_page()
        if not shown.get_pinned():
            self._tabs.close_page(shown)

    def _show_menu(self) -> None:
        """Under the tab that is shown, what can be done there, each with its keys, so that the
        menu reminds of them; which keys and why: D_keys. What the tab has nothing to do it to is
        greyed out, so that each action keeps its place."""
        shown = self._tabs.get_selected_page()
        tab = shown.get_child()
        in_vm = _vm_of(tab) is not None
        actions = [
            Action("New Terminal", self._open_terminal if in_vm else None, "<Alt>t"),
            Action(
                "Open in code-server",
                self._open_code if isinstance(tab, TerminalTab) else None,
                "<Alt>i",
            ),
            Action("Open in lazygit", self._open_lazygit if in_vm else None, "g"),
            Action("Close Tab", self._close_shown if in_vm else None, "<Control><Alt>w"),
            Action("Go to Projects", self._show_projects if in_vm else None, "<Alt>0"),
            Action(
                "Preferences",
                lambda: Preferences(self._style, self._guard, self._gpu).present(self),
                "comma",
            ),
        ]
        self._menu = ActionMenu(actions, self._from_menu)

        def closed(_: ActionMenu) -> None:
            self._menu = None

        self._menu.connect("closed", closed)
        self._title_bar.pop_up(self._menu, shown)

    def _from_menu(self, key: int, code: int, held: Gdk.ModifierType) -> Run | None:
        """What a key of Horda's does once the menu closed: what it does elsewhere, but Alt+A only
        closes the menu."""
        run = self._keys(key, code, held)
        return (lambda: None) if run == self._show_menu else run

    def _found(self, vm: VM, sessions: list[Session], problem: str | None) -> None:
        """A tab for each session that has none yet, at the end, in the background, the oldest
        first; and if the VM didn't say which sessions it has, why."""
        terminals = [page.get_child() for page in self._tabs.get_pages()]
        shown = [tab for tab in terminals if isinstance(tab, TerminalTab) and tab.vm.id == vm.id]
        for session in sessions[:MOST_SESSIONS]:
            if not any(tab.shows(session) for tab in shown):
                terminal = TerminalTab(vm, session.folder, self._master(vm), listed=session)
                self._add_terminal(terminal)
        if len(sessions) > MOST_SESSIONS:
            problem = f"{len(sessions)} sessions, and only the first {MOST_SESSIONS} get a tab"
        if problem is not None:
            said = f"Horda can't show every terminal in {vm.label}: {problem}"
            self._toasts.add_toast(Adw.Toast(title=said, use_markup=False, timeout=0))

    def _master(self, vm: VM) -> Master:
        """The connection that the VM's terminals share, see D_shared_connections."""
        if vm.id not in self._masters:
            self._masters[vm.id] = Master(vm, self._guard)
        return self._masters[vm.id]

    def _restyle(self) -> None:
        for page in self._tabs.get_pages():
            tab = page.get_child()
            if isinstance(tab, TerminalTab):
                tab.set_theme(self._style.theme)
                tab.set_font(self._style.font)

    def _add_terminal(self, terminal: TerminalTab, position: int | None = None) -> Adw.TabPage:
        """Its title names the folder it started in, which it keeps, and its icon says it is a
        terminal, or lazygit, as its tooltip does too."""
        terminal.zoom(self._zoom)
        terminal.set_theme(self._style.theme)
        terminal.set_font(self._style.font)
        if position is None:
            page = self._tabs.append(terminal)
        else:
            page = self._tabs.insert(terminal, position)
        vm, where = terminal.vm, terminal.where
        page.set_title(terminal.name)
        page.set_icon(LAZYGIT_ICON if terminal.lazygit else TERMINAL_ICON)
        program = " · lazygit" if terminal.lazygit else ""
        page.set_tooltip(GLib.markup_escape_text(f"{vm.label} · {where}{program}"))
        self._paint(vm)
        return page

    def _pressed(self, key: int, code: int, held: Gdk.ModifierType) -> bool:
        """Takes the keys that are Horda's, and lets the others go on to the tab. While Alt+A's menu
        is open, every key is the menu's: it comes here until the menu has the keyboard, which may
        take a moment. See R_gtk_keys."""
        if self._menu is not None:
            self._menu.press(key, code, held)
            return True
        run = self._keys(key, code, held)
        if run is not None:
            run()
        return run is not None

    def _keys(self, key: int, code: int, held: Gdk.ModifierType) -> Run | None:
        """What a key of Horda's does; None for any other key."""
        held &= Gtk.accelerator_get_default_mod_mask()
        if held == Gdk.ModifierType.ALT_MASK:
            return self._alt_keys(key, code)
        if held == Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SHIFT_MASK:
            return self._move_tab(key)
        if held == Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK:
            return self._close_shown if Gdk.keyval_to_lower(key) == Gdk.KEY_w else None
        if held & ~Gdk.ModifierType.SHIFT_MASK == Gdk.ModifierType.CONTROL_MASK:
            return self._zoom_keys(key, code)
        return None

    def _alt_keys(self, key: int, code: int) -> Run | None:
        """Alt+1 to Alt+9 show the first to the ninth tab after Projects, Alt+0 and Alt+Home show
        Projects, Alt+Page Up and Alt+Page Down the tab before or after. Alt+T opens a terminal,
        Alt+I a terminal's code-server, Alt+A the menu. Which keys and why: D_keys.

        A digit by the key's place: on a French, Czech or Slovak keyboard, the key 1 types `&` or
        `+`, and the digit needs Shift. See R_gtk_keys.
        """
        letter = Gdk.keyval_to_lower(key)
        if key in PREVIOUS_KEYS:
            return lambda: self._tabs.select_previous_page()
        if key in NEXT_KEYS:
            return lambda: self._tabs.select_next_page()
        if key in HOME_KEYS or code == ZERO_KEY:
            return self._show_projects
        if code in DIGIT_KEYS:
            return lambda: self._show_nth(DIGIT_KEYS.index(code) + 1)
        if letter == Gdk.KEY_t:
            return self._open_terminal
        if letter == Gdk.KEY_i:
            return self._open_code
        if letter == Gdk.KEY_a:
            return self._show_menu
        return None

    def _show_projects(self) -> None:
        """With the focus in the search, as Projects is gone to for finding a folder: the tab view
        would give it back to where it was, such as the new box's hostname. See R_gtk_keys."""
        self._tabs.set_selected_page(self._tabs.get_nth_page(0))
        self._projects.focus_search()

    def _show_nth(self, nth: int) -> None:
        if nth < self._tabs.get_n_pages():
            self._tabs.set_selected_page(self._tabs.get_nth_page(nth))

    def _move_tab(self, key: int) -> Run | None:
        """Shift+Alt+Page Up and Shift+Alt+Page Down move the tab that is shown one place over, as
        dragging it does. Projects stays first, as it is pinned. See R_adw_tab_bar."""
        shown = self._tabs.get_selected_page()
        if key in PREVIOUS_KEYS:
            return lambda: self._tabs.reorder_backward(shown)
        if key in NEXT_KEYS:
            return lambda: self._tabs.reorder_forward(shown)
        return None

    def _zoom_keys(self, key: int, code: int) -> Run | None:
        """Ctrl+= or Ctrl++ zooms every page and terminal in, Ctrl+- out, and Ctrl+0 back to 100 %.

        Shift or not, by what the key types, as browsers do: `+` needs Shift on a US keyboard and
        `=` on a German one. But 0 by the key's place, as on a French keyboard it types `à`. See
        R_gtk_keys.
        """
        if key in ZOOM_IN:
            level = next((step for step in ZOOMS if step > self._zoom), self._zoom)
        elif key in ZOOM_OUT:
            level = next((step for step in reversed(ZOOMS) if step < self._zoom), self._zoom)
        elif code == ZERO_KEY or key == Gdk.KEY_KP_0:
            level = 1.0
        else:
            return None
        return lambda: self._zoom_pages(level)

    def _zoom_pages(self, level: float) -> None:
        """One zoom for all pages and terminals, as for tired eyes all are too small; one per VM
        could come later. Says how far, as browsers do, and if it can't be kept, why."""
        self._zoom = level
        for page in self._tabs.get_pages():
            tab = page.get_child()
            if isinstance(tab, CodeTab | TerminalTab):
                tab.zoom(level)
        said, timeout = f"Zoom {round(level * 100)} %", 2
        try:
            state.save_zoom(self._state_path, level)
        except (StateError, OSError) as e:
            said, timeout = f"{said}, gone once Horda ends: {e}", 0
        # At once, instead of the toast before, which would otherwise be shown first.
        if self._toast is not None:
            self._toast.dismiss()
        self._toast = Adw.Toast(
            title=said, use_markup=False, timeout=timeout, priority=Adw.ToastPriority.HIGH
        )
        self._toasts.add_toast(self._toast)


def _vm_of(tab: Gtk.Widget) -> VM | None:
    """The VM whose folder or shell a tab shows; None for the projects."""
    if isinstance(tab, CodeTab):
        vm: VM = tab.folder.vm
        return vm
    if isinstance(tab, TerminalTab):
        return tab.vm
    return None
