"""What a test sees in the window, and how it gets to a folder."""

from collections.abc import Iterator
from pathlib import Path

from horda.ui.window import Window
from tests.desktop import Desktop, wait_until

from gi.repository import Adw, Gio, GLib, Gtk, WebKit  # isort: skip - after horda.ui, which picks the versions


def widgets(parent: Gtk.Widget) -> Iterator[Gtk.Widget]:
    """Everything visible below a widget, top to bottom."""
    child = parent.get_first_child()
    while child is not None:
        if child.get_mapped():
            yield child
            yield from widgets(child)
        child = child.get_next_sibling()


def rows(window: Window) -> dict[str, str]:
    """The VMs or the folders, whichever are shown, with what is said about each."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {row.get_title(): row.get_subtitle() for row in shown}


def labels(window: Window) -> str:
    return "\n".join(w.get_label() for w in widgets(window) if isinstance(w, Gtk.Label))


def meters(window: Window) -> str:
    return " ".join(w.get_text() for w in widgets(window) if isinstance(w, Gtk.ProgressBar))


def searched(window: Window) -> str:
    """What is in the search."""
    return next(w.get_text() for w in widgets(window) if isinstance(w, Gtk.SearchEntry))


def row(window: Window, title: str) -> Adw.ActionRow:
    """The VM or the folder of this name."""
    return next(
        w for w in widgets(window) if isinstance(w, Adw.ActionRow) and w.get_title() == title
    )


def button(window: Window, name: str) -> Gtk.Button:
    """A visible button with this label or tooltip."""
    buttons = (w for w in widgets(window) if isinstance(w, Gtk.Button))
    return next(b for b in buttons if name in (b.get_label() or b.get_tooltip_text() or ""))


def page(window: Window) -> str:
    """The title of the web page that is shown."""
    return next((w.get_title() for w in widgets(window) if isinstance(w, WebKit.WebView)), "")


def open_folder(window: Window, desktop: Desktop, name: str) -> None:
    wait_until(lambda: "running" in str(rows(window)) and "looking" not in str(rows(window)))
    desktop.type(name)
    desktop.press("Enter")


def text(window: Window) -> str:
    """Everything there is to read, in the web page too."""
    words = "return document.title + '\\n' + (document.body?.innerText ?? '')"
    return "\n".join([labels(window), meters(window), *_ask_pages(window, words)])


def save_png(window: Window, path: Path) -> None:
    """A picture of the window as it is now."""
    # code-server's text is there a second or two before it can be seen.
    drawn = "for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame)"
    _ask_pages(window, drawn)
    # The window itself is also a moment late, and a new tab slides in.
    settled = []
    GLib.timeout_add(500, lambda: settled.append(True))
    wait_until(lambda: settled)
    snapshot = Gtk.Snapshot()
    paintable = Gtk.WidgetPaintable(widget=window)
    paintable.snapshot(snapshot, window.get_width(), window.get_height())
    texture = window.get_renderer().render_texture(snapshot.to_node(), None)
    assert texture.save_to_png(str(path)), f"can't write {path}"


def _ask_pages(window: Window, script: str) -> list[str]:
    """What the body of a JavaScript function returns in the page that is shown, if one is."""
    pages = [w for w in widgets(window) if isinstance(w, WebKit.WebView)]
    answers = []

    def answered(web: WebKit.WebView, result: Gio.AsyncResult) -> None:
        try:
            answers.append(web.call_async_javascript_function_finish(result).to_string())
        except GLib.Error as e:
            answers.append(f"the page doesn't answer: {e.message}")

    for web in pages:
        web.call_async_javascript_function(script, -1, None, None, None, None, answered)
    wait_until(lambda: len(answers) == len(pages), 10)
    return answers
