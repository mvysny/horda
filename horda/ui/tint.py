"""A VM's colour on what belongs to it: its tabs, and the pill with its name on its folders."""

from functools import cache

from gi.repository import Gdk, Gtk

from horda import state

TINTED = "horda-vm-"
"""The start of the class of a tinted widget, which ends with the colour's hex digits."""

PILL = "horda-pill"
"""The class of a pill."""

TINT = """
.horda-tab.{name} {{ background-color: alpha({colour}, 0.16); }}
.horda-tab.{name}:hover {{ background-color: alpha({colour}, 0.24); }}
.horda-tab.{name}.shown {{
  background-color: alpha({colour}, 0.34);
  background-image: linear-gradient(to top, {colour} 3px, transparent 3px);
}}
.{pill}.{name} {{ background-color: alpha({colour}, 0.30); }}
"""
"""A tab tinted with its VM's colour, deeper under the pointer and deeper still when it is shown,
which also stands on a line of the full colour. A pill about as deep as the tab that is shown, so
that it looks like the tab its folder opens."""

PILL_STYLE = f"""
.{PILL} {{
  padding: 3px 10px; border-radius: 999px; font-size: smaller; font-weight: 600;
  background-color: alpha(currentColor, 0.10);
}}
"""
"""Grey, for a VM without a colour; see `TINT` for one with."""


def pill(text: str, colour: str | None) -> Gtk.Label:
    """The text, plain and never markup, on a pill tinted with `#rrggbb`, or grey for None."""
    label = Gtk.Label(label=text, valign=Gtk.Align.CENTER, css_classes=[PILL])
    style(label.get_display(), PILL_STYLE)
    paint(label, colour)
    return label


def paint(widget: Gtk.Widget, colour: str | None) -> None:
    """Tints the widget with `#rrggbb`; None takes the tint away."""
    for name in widget.get_css_classes():
        if name.startswith(TINTED):
            widget.remove_css_class(name)
    if colour is not None:
        widget.add_css_class(_tint(widget.get_display(), colour))


@cache
def style(display: Gdk.Display, css: str) -> None:
    """Adds the style sheet to the display, once, however often a window or a row asks."""
    provider = Gtk.CssProvider()
    provider.load_from_string(css)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


def _tint(display: Gdk.Display, colour: str) -> str:
    """The class of a widget tinted with `#rrggbb`, whose style is added to the display."""
    # Checked again: it becomes part of the style sheet.
    assert state.COLOUR.fullmatch(colour), colour
    name = TINTED + colour.removeprefix("#")
    style(display, TINT.format(name=name, colour=colour, pill=PILL))
    return name
