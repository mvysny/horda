"""The first tab."""

from functools import partial

from gi.repository import Adw, Gtk

from horda import projects, ssh
from horda.config import VM
from horda.projects import Project


class ProjectRow(Adw.ActionRow):
    """One project: its name, its VM and where it is."""

    def __init__(self, project: Project) -> None:
        # Without use_markup=False, a folder called "<b>" in a VM would be read as markup.
        super().__init__(use_markup=False)
        self.project = project
        self.set_title(project.name)
        self.set_subtitle(f"{project.vm.name} · {project.path}")


class ProjectsTab(Gtk.Box):
    """The projects of every VM in one list, narrowed down by typing. Asks the VMs by itself."""

    def __init__(self, vms: list[VM]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(self, f"set_margin_{side}")(24)

        self._search = Gtk.SearchEntry(placeholder_text="Project name")
        self._list = Gtk.ListBox(css_classes=["boxed-list"], valign=Gtk.Align.START)
        self._search.connect("search-changed", lambda _: self._list.invalidate_filter())
        self._list.set_filter_func(lambda row: row.project.matches(self._search.get_text()))
        self._list.set_sort_func(_by_name)
        self._empty = Gtk.Label(label="Looking for projects…", margin_top=24, margin_bottom=24)
        self._list.set_placeholder(self._empty)
        self._problems = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        self.append(self._search)
        self.append(self._problems)
        self.append(Gtk.ScrolledWindow(child=self._list, vexpand=True))

        # Also when coming back from another tab: typing always goes to the search.
        self.connect("map", lambda _: self._search.grab_focus())

        self._unanswered = len(vms)
        for vm in vms:
            ssh.ask(vm, projects.LIST_COMMAND, partial(self._show, vm))

    def _show(self, vm: VM, answer: ssh.Answer) -> None:
        for project in projects.parse(vm, answer.output):
            self._list.append(ProjectRow(project))
        if answer.error is not None:
            problem = Gtk.Label(label=f"{vm.name}: {answer.error}", wrap=True, xalign=0)
            problem.add_css_class("error")
            self._problems.append(problem)
        self._unanswered -= 1
        if self._unanswered == 0:
            self._empty.set_label("No such project")


def _by_name(a: ProjectRow, b: ProjectRow) -> int:
    ours, theirs = (
        (row.project.name.casefold(), row.project.vm.name, row.project.path) for row in (a, b)
    )
    return (ours > theirs) - (ours < theirs)
