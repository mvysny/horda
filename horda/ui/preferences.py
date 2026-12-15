"""Horda's preferences."""

from collections.abc import Callable
from functools import cache

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango, Vte

from horda.gpu import Gpu
from horda.guard import Guard
from horda.state import StateError
from horda.terminal_style import TerminalStyle
from horda.themes import Theme
from horda.ui.theme_list import ThemeList, paint

SAMPLE = (
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ ls\r\n"
    "\x1b[1;32mbuild.sh\x1b[0m  README.md  \x1b[1;34msrc\x1b[0m  \x1b[1;34mtests\x1b[0m\r\n"
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ git status --short\r\n"
    " \x1b[31mM\x1b[0m src/shop.py\r\n"
    "\x1b[31m??\x1b[0m src/basket.py\r\n"
    + "".join(f"\x1b[{40 + i}m   " for i in range(8))
    + "".join(f"\x1b[{100 + i}m   " for i in range(8))
    + "\x1b[0m\r\n"
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ "
)
"""What the preview shows: a shell's prompt, the colours that `ls` and `git` give, and the 16 of
the palette."""

CSS = ".horda-preview { padding: 10px 12px; border-radius: 12px; }"
"""The text off the rounded corners, which the terminal's background fills too."""


ONLY_CLEAN = "Connect only to VMs that no other VM can pose as"

ONLY_CLEAN_DETAIL = (
    "Needs libvirt's clean-traffic filter with a fixed IP on every VM of the box's network;"
    " virtui's health check adds it."
)

GPU = "Draw pages with the GPU"

GPU_DETAIL = (
    "WebKit's hardware acceleration. Off, the processor alone draws code-server's pages, which may"
    " be slower. Counts from Horda's next start."
)


class Preferences(Adw.PreferencesDialog):
    """Horda's settings, a page each, which libadwaita shows as tabs, see R_gtk_keys."""

    def __init__(self, style: TerminalStyle, guard: Guard, gpu: Gpu) -> None:
        super().__init__(title="Preferences")
        self.add(TerminalPage(style))
        self.add(AdvancedPage(guard, gpu))


class AdvancedPage(Adw.PreferencesPage):
    """Whether Horda connects to a VM whose network lets another VM pose as it, see horda.guard,
    and whether WebKit draws the pages with the GPU, see horda.gpu.

    The first counts from the next connection on, the second from Horda's next start. If the state
    file can't keep one, the page says so under it.
    """

    def __init__(self, guard: Guard, gpu: Gpu) -> None:
        super().__init__(title="Advanced", icon_name="preferences-other-symbolic")
        lost = "This is gone once Horda ends"
        self.add(
            _Switch(ONLY_CLEAN, ONLY_CLEAN_DETAIL, guard.only_clean, guard.set_only_clean, lost)
        )
        lost = "Horda can't keep this, so it changes nothing"
        self.add(_Switch(GPU, GPU_DETAIL, gpu.wanted, gpu.want, lost))


class _Switch(Adw.PreferencesGroup):
    """A switch that `keep` keeps each time it is turned. If that raises StateError or OSError,
    the group says so under the switch: `lost`, and why."""

    def __init__(
        self, title: str, detail: str, on: bool, keep: Callable[[bool], None], lost: str
    ) -> None:
        super().__init__()
        self._keep = keep
        self._lost = lost
        self._switch = Adw.SwitchRow(title=title, subtitle=detail, active=on)
        self._switch.connect("notify::active", lambda *_: self._turned())
        self._problem = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"])
        self.add(self._switch)
        self.add(self._problem)

    def _turned(self) -> None:
        try:
            self._keep(self._switch.get_active())
            self._problem.set_visible(False)
        except (StateError, OSError) as e:
            self._problem.set_label(f"{self._lost}: {e}")
            self._problem.set_visible(True)


class TerminalPage(Adw.PreferencesPage):
    """How the terminals look: a few lines to try it on, the font and the colours.

    What the user picks, every terminal shows at once. The font is any monospace one there is, at
    any size, from GTK's font dialog; the colours come from the list of themes. If the state file
    can't keep them, the page says so.
    """

    def __init__(self, style: TerminalStyle) -> None:
        super().__init__(title="Terminal", icon_name="utilities-terminal-symbolic")
        self._style = style
        self._preview = _Preview(style.theme, style.font)
        self._problem = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"])
        font = _FontButton(style.font, self._pick_font, self._say)
        font_row = Adw.ActionRow(title="Font", activatable_widget=font)
        font_row.add_suffix(font)

        tried = Adw.PreferencesGroup()
        tried.add(self._preview)
        tried.add(self._problem)
        fonts = Adw.PreferencesGroup()
        fonts.add(font_row)
        colours = Adw.PreferencesGroup(title="Colours")
        colours.add(ThemeList(style.theme, self._pick_theme))
        for group in (tried, fonts, colours):
            self.add(group)

    def _pick_font(self, font: str) -> None:
        self._preview.set_look(self._style.theme, font)
        try:
            self._style.set_font(font)
            self._problem.set_visible(False)
        except (StateError, OSError) as e:
            self._say(f"This font is gone once Horda ends: {e}")

    def _pick_theme(self, theme: Theme) -> None:
        self._preview.set_look(theme, self._style.font)
        try:
            self._style.set_theme(theme)
            self._problem.set_visible(False)
        except (StateError, OSError) as e:
            self._say(f"These colours are gone once Horda ends: {e}")

    def _say(self, problem: str) -> None:
        self._problem.set_label(problem)
        self._problem.set_visible(True)


class _FontButton(Gtk.Button):
    """The font, written in itself. A click picks another in GTK's font dialog, among the
    monospace ones; `on_pick` gets it as Pango describes it, and `on_problem` what went wrong.

    Not Gtk.FontDialogButton, which leaves the focus nowhere once its dialog closes: Escape would no
    longer close the preferences. See R_gtk_font_dialog.
    """

    def __init__(
        self, font: str, on_pick: Callable[[str], None], on_problem: Callable[[str], None]
    ) -> None:
        super().__init__(valign=Gtk.Align.CENTER)
        self._on_pick = on_pick
        self._on_problem = on_problem
        self._dialog = Gtk.FontDialog(
            title="Terminal Font", filter=Gtk.CustomFilter.new(_monospace)
        )
        self._font = Pango.FontDescription.from_string(font)
        self._show()
        self.connect("clicked", lambda _: self._choose())

    def _choose(self) -> None:
        def chosen(dialog: Gtk.FontDialog, result: Gio.AsyncResult) -> None:
            self.grab_focus()
            try:
                font = dialog.choose_font_finish(result)
            except GLib.Error as e:
                if not e.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                    self._on_problem(f"GTK's font dialog failed: {e.message}")
                return
            self._font = font
            self._show()
            self._on_pick(font.to_string())

        self._dialog.choose_font(self.get_root(), self._font, None, chosen)

    def _show(self) -> None:
        self.set_label(self._font.to_string())
        face = self._font.copy()
        face.unset_fields(Pango.FontMask.SIZE)
        written = Pango.AttrList()
        written.insert(Pango.attr_font_desc_new(face))
        self.get_child().set_attributes(written)


class _Preview(Vte.Terminal):
    """SAMPLE, in a font and a theme. Horda's own text, never a VM's; it takes no keys."""

    def __init__(self, theme: Theme, font: str) -> None:
        super().__init__(
            input_enabled=False,
            focusable=False,
            scrollback_lines=0,
            cursor_blink_mode=Vte.CursorBlinkMode.OFF,
            overflow=Gtk.Overflow.HIDDEN,
            css_classes=["horda-preview"],
        )
        _style(self.get_display())
        self.set_size(60, SAMPLE.count("\n") + 1)
        self.feed(SAMPLE.encode())
        self.set_look(theme, font)

    def set_look(self, theme: Theme, font: str) -> None:
        paint(self, theme)
        self.set_font(Pango.FontDescription.from_string(font))


def _monospace(item: Pango.FontFamily | Pango.FontFace) -> bool:
    """GTK's font dialog lists families or their faces, depending on its level."""
    family = item if isinstance(item, Pango.FontFamily) else item.get_family()
    return bool(family.is_monospace())


@cache
def _style(display: Gdk.Display) -> None:
    """Once for each display."""
    css = Gtk.CssProvider()
    css.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
