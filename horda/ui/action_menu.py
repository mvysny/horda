"""The menu that Alt+A opens."""

from collections.abc import Callable
from dataclasses import dataclass

from gi.repository import Adw, Gdk, GLib, Gtk

Run = Callable[[], object]
"""What an action does."""


@dataclass(frozen=True)
class Action:
    """A line of the menu."""

    title: str
    run: Run | None
    """None where the tab that is shown has nothing to do it to: the line is greyed out."""
    keys: str
    """The keys that do it, as GTK writes them, such as `<Alt>t`."""


class ActionMenu(Gtk.Popover):
    """A line for each action, with the keys that do it, so that the menu reminds of them.

    In the menu, the last of an action's keys does it, whatever is held with it, as T and Alt+T do
    for Alt+T; and so do Enter on its line, and a click. Any other key does what `elsewhere` says,
    if anything: the menu closes, and then the key does that. Escape or a click elsewhere closes
    the menu.

    Once the menu is closed, the focus goes back to where it was, and then what was picked runs, so
    that it may move the focus, as a new tab does. GTK would move the focus itself, but later, and
    maybe over what was picked did. See R_gtk_keys.
    """

    def __init__(
        self, actions: list[Action], elsewhere: Callable[[int, int, Gdk.ModifierType], Run | None]
    ) -> None:
        super().__init__()
        self._elsewhere = elsewhere
        self._picked: Run | None = None
        self._before: Gtk.Widget | None = None
        """What had the focus before the menu opened."""
        self._keys: dict[int, Run] = {}
        lines = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"]
        )
        for action in actions:
            line = Gtk.Box(spacing=24)
            line.append(Gtk.Label(label=action.title, xalign=0, hexpand=True))
            line.append(Adw.ShortcutLabel(accelerator=action.keys))
            lines.append(Gtk.ListBoxRow(child=line, sensitive=action.run is not None))
            if action.run is not None:
                key = Gtk.accelerator_parse(action.keys)[1]
                self._keys[Gdk.keyval_to_lower(key)] = action.run
        lines.connect("row-activated", lambda _, row: self._pick(actions[row.get_index()].run))
        self.set_child(lines)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _, key, code, held: self._pressed(key, code, held))
        self.add_controller(keys)
        self.connect("closed", lambda _: GLib.idle_add(self._closed))

    def do_show(self) -> None:
        """Before the popover takes the focus."""
        root = self.get_root()
        self._before = None if root is None else root.get_focus()
        Gtk.Popover.do_show(self)

    def press(self, key: int, code: int, held: Gdk.ModifierType) -> None:
        """A key that came to the window, as before the menu has the keyboard."""
        if not self._pressed(key, code, held) and key == Gdk.KEY_Escape:
            self.popdown()

    def _pressed(self, key: int, code: int, held: Gdk.ModifierType) -> bool:
        run = self._keys.get(Gdk.keyval_to_lower(key)) or self._elsewhere(key, code, held)
        if run is None:
            return False  # to the lines, such as Down and Enter; Escape closes the menu
        self._pick(run)
        return True

    def _pick(self, run: Run | None) -> None:
        self._picked = run
        self.popdown()

    def _closed(self) -> bool:
        """Gives the focus back, unless GTK moved it already, and runs what was picked."""
        root = self.get_root()
        focus = None if root is None else root.get_focus()
        before, self._before = self._before, None
        in_menu = focus is None or focus.is_ancestor(self)
        if in_menu and before is not None and before.get_mapped():
            before.grab_focus()
        picked, self._picked = self._picked, None
        if picked is not None:
            picked()
        return False
