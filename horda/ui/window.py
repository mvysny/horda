"""Horda's only window."""

from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

from horda import config
from horda.ui.projects_tab import ProjectsTab

EXAMPLE = """[[vm]]
name = "web"
ssh = "dev@web-vm"    # or a Host from ~/.ssh/config"""


class Window(Adw.ApplicationWindow):
    """A tab bar that starts with the projects, or a hint if the config is unusable."""

    def __init__(self, app: Adw.Application, config_path: Path) -> None:
        super().__init__(application=app, title="Horda", default_width=1280, default_height=800)
        frame = Adw.ToolbarView()
        frame.add_top_bar(Adw.HeaderBar())
        self.set_content(frame)
        try:
            vms = config.load(config_path)
        except config.ConfigError as e:
            frame.set_content(_config_hint(str(e)))
            return
        self._tabs = Adw.TabView()
        # Pinned: always the first tab, and it can't be closed.
        page = self._tabs.append_pinned(ProjectsTab(vms))
        page.set_title("Projects")
        page.set_icon(Gio.ThemedIcon.new("view-list-symbolic"))
        frame.add_top_bar(Adw.TabBar(view=self._tabs, autohide=False))
        frame.set_content(self._tabs)


def _config_hint(problem: str) -> Gtk.Widget:
    return Adw.StatusPage(
        title="Which VMs do you have?",
        description=GLib.markup_escape_text(f"{problem}\nName each one like this:"),
        child=Gtk.Label(label=EXAMPLE, selectable=True, css_classes=["monospace"]),
    )
