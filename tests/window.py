"""What a test sees in the window, and how it gets to a folder."""

import http.client
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

from horda.ui.action_menu import ActionMenu
from horda.ui.tint import PILL, TINTED
from horda.ui.title_bar import TitleBar
from horda.ui.vm_row import STATUS
from horda.ui.window import LAZYGIT_ICON, TERMINAL_ICON, Window
from tests.desktop import Desktop, wait_until

from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk, Vte, WebKit  # isort: skip - after horda.ui, which picks the versions


def widgets(parent: Gtk.Widget) -> Iterator[Gtk.Widget]:
    """Everything visible below a widget, top to bottom."""
    child = parent.get_first_child()
    while child is not None:
        if child.get_mapped():
            yield child
            yield from widgets(child)
        child = child.get_next_sibling()


def rows(window: Window) -> dict[str, str]:
    """The VMs or the folders, whichever are shown, with what is said about each: a VM's starts
    with its state, from its icon's tooltip, a folder's ends with its VM's name in brackets, from
    its pill."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {row.get_title(): _about(row) for row in shown}


def _about(row: Adw.ActionRow) -> str:
    said = row.get_subtitle()
    if (pill := _pill(row)) is not None:
        return f"{said} [{pill.get_label()}]"
    status = next((w for w in widgets(row) if w.has_css_class(STATUS)), None)
    if status is not None:
        state = status.get_tooltip_text()
        return f"{state} · {said}" if said else state
    return said


def pills(window: Window) -> dict[str, str | None]:
    """The folders that are shown, by name, with the colour of each one's pill."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {row.get_title(): _tint(pill) for row in shown if (pill := _pill(row)) is not None}


def _pill(row: Adw.ActionRow) -> Gtk.Label | None:
    """The pill with the VM's name on a folder's row."""
    return next((w for w in widgets(row) if w.has_css_class(PILL)), None)


def groups(window: Window) -> list[tuple[str, list[str]]]:
    """The groups of rows that are shown, each with its title and the titles of its rows."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.PreferencesGroup))
    return [
        (group.get_title(), [w.get_title() for w in widgets(group) if isinstance(w, Adw.ActionRow)])
        for group in shown
    ]


def labels(window: Window) -> str:
    return "\n".join(w.get_label() for w in widgets(window) if isinstance(w, Gtk.Label))


def meters(window: Window) -> str:
    return " ".join(w.get_text() for w in widgets(window) if isinstance(w, Gtk.ProgressBar))


def waiting(window: Window) -> bool:
    """Whether a spinner is shown, as for a VM that starts or shuts down."""
    return any(isinstance(w, Adw.Spinner) for w in widgets(window))


def searched(window: Window) -> str:
    """What is in the search."""
    return next(w.get_text() for w in widgets(window) if isinstance(w, Gtk.SearchEntry))


def row(window: Window, title: str) -> Adw.ActionRow:
    """The VM or the folder of this name."""
    return next(
        w for w in widgets(window) if isinstance(w, Adw.ActionRow) and w.get_title() == title
    )


def button(window: Window, name: str) -> Gtk.Button | Gtk.MenuButton:
    """A visible button with this label or tooltip, also a label beside an icon."""
    buttons = (w for w in widgets(window) if isinstance(w, Gtk.Button | Gtk.MenuButton))

    def said(button: Gtk.Button | Gtk.MenuButton) -> str:
        content = button.get_child()
        if isinstance(content, Adw.ButtonContent):
            return content.get_label()
        return button.get_label() or button.get_tooltip_text() or ""

    return next(b for b in buttons if name in said(b))


def tabs(window: Window) -> list[tuple[str, str | None]]:
    """The tabs of folders and terminals in their order: what each says, see `said`, and the
    colour it is tinted with."""
    titled = (tab for tab in _tabs(window) if any(isinstance(w, Gtk.Label) for w in widgets(tab)))
    return [(said(tab), _tint(tab)) for tab in titled]


def titles(window: Window) -> list[str]:
    """Of the folders' and terminals' tabs, in their order."""
    return [title for title, _ in tabs(window)]


def said(tab: Gtk.Widget) -> str:
    """What a tab in the title bar says: its title, after `>_ ` if its icon is a terminal's, or
    after `⎇ ` if it is lazygit's. Projects shows only its icon, and its title as the tooltip."""
    label = next((w for w in widgets(tab) if isinstance(w, Gtk.Label)), None)
    if label is None:
        return tab.get_tooltip_text() or ""
    return _with_icon(label.get_label(), tab.get_first_child().get_gicon())


def _with_icon(title: str, icon: Gio.Icon | None) -> str:
    if icon is not None and icon.equal(TERMINAL_ICON):
        return f">_ {title}"
    if icon is not None and icon.equal(LAZYGIT_ICON):
        return f"⎇ {title}"
    return title


def _tabs(window: Window) -> list[Gtk.Widget]:
    """The tabs in the title bar, in their order."""
    bar = next(w for w in widgets(window) if isinstance(w, TitleBar))
    return [w for w in widgets(bar) if w.get_accessible_role() == Gtk.AccessibleRole.TAB]


def menu(window: Window) -> list[str]:
    """The lines of Alt+A's menu, if it is open: each action's title and its keys, as GTK writes
    them, and whether it is greyed out."""
    shown = next((w for w in widgets(window) if isinstance(w, ActionMenu)), None)
    if shown is None:
        return []
    lines = [w for w in widgets(shown) if isinstance(w, Gtk.ListBoxRow)]
    return [_line(line) for line in lines]


def menu_closed(window: Window) -> None:
    """Waits until Alt+A's menu is closed, the focus is out of it, and the compositor has heard it:
    until then, the next key would go to the menu."""

    def closed() -> bool:
        focus = window.get_focus()
        return not menu(window) and (focus is None or focus.get_ancestor(ActionMenu) is None)

    wait_until(closed)
    window.get_display().sync()


def _line(line: Gtk.ListBoxRow) -> str:
    title = next(w for w in widgets(line) if isinstance(w, Gtk.Label)).get_label()
    keys = next(w for w in widgets(line) if isinstance(w, Adw.ShortcutLabel)).get_accelerator()
    return f"{title} {keys}" + ("" if line.get_sensitive() else " (greyed)")


def menu_points_at(window: Window, title: str) -> bool:
    """Whether Alt+A's menu points at the tab that says this, see `said`."""
    shown = next(w for w in widgets(window) if isinstance(w, ActionMenu))
    at = shown.get_pointing_to()[1]
    bounds = tab(window, title).compute_bounds(shown.get_parent())[1]
    return (at.x, at.y, at.width, at.height) == tuple(
        round(n) for n in (bounds.get_x(), bounds.get_y(), bounds.get_width(), bounds.get_height())
    )


def _tint(tinted: Gtk.Widget) -> str | None:
    """`#rrggbb`, from the class that tints a tab or a pill; None if none does."""
    found = (name for name in tinted.get_css_classes() if name.startswith(TINTED))
    return next((f"#{name.removeprefix(TINTED)}" for name in found), None)


def drag_tab(
    window: Window, desktop: Desktop, title: str, onto: str | None = None, down: float = 0
) -> None:
    """Drags the tab of this title with the pointer onto the place of another one, or this far
    down, and drops it."""
    start = _point_at(window, desktop, tab(window, title))
    desktop.button(True)
    # As a hand does: GTK starts no drag in the first 100 ms of a press. See R_gtk_drag.
    held = time.monotonic() + 0.2
    wait_until(lambda: time.monotonic() > held)
    end = start if onto is None else _centre(window, tab(window, onto))
    # A first step starts the drag, so it goes past GTK's threshold also to a narrow tab next door;
    # the rest go to the tab it is dropped on.
    x, y = end.x - start.x, down
    past = Gtk.Settings.get_default().get_property("gtk-dnd-drag-threshold") + 2
    first = max(0.1, past / max(abs(x), abs(y)))
    desktop.move(x * first, y * first, 1)
    desktop.move(x * (1 - first), y * (1 - first), 9)
    desktop.button(False)


def click(window: Window, desktop: Desktop, widget: Gtk.Widget, button: str = "left") -> None:
    """Clicks the middle of the widget with the pointer, with a button of `desktop.BUTTONS`."""
    _point_at(window, desktop, widget)
    desktop.button(True, button)
    desktop.button(False, button)


def _point_at(window: Window, desktop: Desktop, widget: Gtk.Widget) -> Graphene.Point:
    """Moves the pointer to the middle of the widget, and says where that is in the window."""
    # Where the pointer is in the window, as the test can't know where the window is on the screen;
    # and again after each move, as a window that just opened still moves into its place under the
    # pointer. See R_headless_keys.
    seen: list[tuple[float, float]] = []
    pointer = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    pointer.connect("motion", lambda _, x, y: seen.append((x, y)))
    window.add_controller(pointer)
    desktop.point()
    centre = _centre(window, widget)
    for moves in range(6):
        x, y = centre.x - seen[-1][0], centre.y - seen[-1][1]
        if abs(x) < 1 and abs(y) < 1:
            break
        if moves == 5:
            raise AssertionError(f"the pointer stays at {seen[-1]}, not at {centre.x, centre.y}")
        desktop.move(x, y, 1)
    window.remove_controller(pointer)
    return centre


def _centre(window: Window, widget: Gtk.Widget) -> Graphene.Point:
    """Where the middle of the widget is in the window. Only once the window has laid it out: a
    tab that just moved or closed has a new place only after the main loop ran, as while the
    pointer moved."""
    return widget.compute_bounds(window)[1].get_center()


def tab(window: Window, title: str) -> Gtk.Widget:
    """The first tab in the title bar that says this, see `said`."""
    found = next((tab for tab in _tabs(window) if said(tab) == title), None)
    if found is None:
        raise AssertionError(f"no tab {title!r}")
    return found


def dots(window: Window) -> dict[str, str | None]:
    """The VMs by name, with the colour of each one's dot."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {
        row.get_title(): colour(menu.get_child().get_paintable())
        for row in shown
        for menu in widgets(row)
        if isinstance(menu, Gtk.MenuButton)
    }


def colour(dot: object) -> str | None:
    """`#rrggbb` in the middle of a dot; None if there is nothing there, as in a ring."""
    if not isinstance(dot, Gdk.Texture):
        return None
    downloader = Gdk.TextureDownloader.new(dot)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
    pixels, stride = downloader.download_bytes()
    middle = dot.get_height() // 2 * stride + dot.get_width() // 2 * 4
    red, green, blue, alpha = pixels.get_data()[middle : middle + 4]
    return f"#{red:02x}{green:02x}{blue:02x}" if alpha else None


def pick_colour(window: Window, desktop: Desktop, vm: str, item: str) -> None:
    """Picks an item of the VM's colour menu, with the keys."""
    wait_until(window.is_active)  # takes the keys again after a dialog
    menu = button(window, f"The colour of {vm}'s tabs")
    menu.grab_focus()
    desktop.press("Enter")

    def focused() -> str:
        focus = window.get_focus()
        return focus.get_property("text") if focus.get_ancestor(Gtk.PopoverMenu) else ""

    wait_until(focused)
    for _ in range(3):
        if focused() == item:
            desktop.press("Enter")
            wait_until(lambda: not menu.get_popover().get_visible())
            # Until the compositor has heard that the menu is gone, the next key would go there.
            window.get_display().sync()
            return
        before = focused()
        desktop.press("Down")
        wait_until(lambda before=before: focused() != before)
    raise AssertionError(f"no {item} in the menu")


def colour_dialog() -> Gtk.ColorChooserDialog:
    """The one that is open."""
    shown: list[Gtk.ColorChooserDialog] = []

    def find() -> bool:
        windows = Gtk.Window.list_toplevels()
        shown[:] = [w for w in windows if isinstance(w, Gtk.ColorChooserDialog) and w.is_active()]
        return bool(shown)

    wait_until(find)
    return shown[0]


def page(window: Window) -> str:
    """The title of the web page that is shown."""
    return next((w.get_title() for w in widgets(window) if isinstance(w, WebKit.WebView)), "")


def zoom(window: Window) -> float:
    """How far the page that is shown is zoomed, as the page itself sees it: it is narrower."""
    web = next(w for w in widgets(window) if isinstance(w, WebKit.WebView))
    width = int(_ask_pages(window, "return innerWidth")[0])
    return round(web.get_width() / width, 2) if width else 0  # 0 until the page is laid out


def gpu(window: Window) -> bool:
    """Whether WebKit draws the page that is shown with the GPU, as Horda told it."""
    web = next(w for w in widgets(window) if isinstance(w, WebKit.WebView))
    policy = web.get_settings().get_hardware_acceleration_policy()
    return bool(policy == WebKit.HardwareAccelerationPolicy.ALWAYS)


def wheeled(window: Window) -> float:
    """The clicks of the wheel that the page shown has seen, as VS Code reads them; down is
    negative. See tests.code_server.PAGE."""
    return float(_ask_pages(window, "return wheeled")[0])


def terminal(window: Window) -> str:
    """What the terminal that is shown shows. Right after a key that opens or switches a tab, still
    the old tab's, until GTK has handled the key: see `open_terminal`."""
    shown = (w for w in widgets(window) if isinstance(w, Vte.Terminal))
    return "\n".join(w.get_text_format(Vte.Format.TEXT) for w in shown)


def open_terminal(window: Window, desktop: Desktop) -> None:
    """Alt+T, and waits until the new terminal is shown and its program printed something. Keys
    typed before that would be lost: a terminal drops them until ssh runs in it (R_vte)."""
    before = {id(w) for w in widgets(window) if isinstance(w, Vte.Terminal)}
    desktop.press("Alt+t")

    def printed() -> bool:
        shown = (w for w in widgets(window) if isinstance(w, Vte.Terminal) and id(w) not in before)
        return any(w.get_text_format(Vte.Format.TEXT).strip() for w in shown)

    wait_until(printed, 10)


def prompted(window: Window) -> bool:
    """Whether bash, as the stand-in for ssh starts it, waits for a command; `#` if root runs it."""
    return terminal(window).rstrip().endswith(("$", "#"))


def tab_order(window: Window) -> list[str]:
    """The titles of the tabs in their order, after `>_ ` for a terminal and `⎇ ` for lazygit, the
    one that is shown in brackets."""
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    shown = view.get_selected_page()
    pages = (view.get_nth_page(i) for i in range(view.get_n_pages()))
    titles = ((p, _with_icon(p.get_title(), p.get_icon())) for p in pages)
    return [f"[{title}]" if p == shown else title for p, title in titles]


def open_folder(window: Window, desktop: Desktop, name: str) -> None:
    """Types its name and Enter at once, also before the VMs have answered."""
    desktop.type(name)
    desktop.press("Enter")


def open_tabs(window: Window, desktop: Desktop, *names: str) -> None:
    """Opens these folders of the VM web, in this order, and goes back to Projects."""
    for name in names:
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))


def fetch(address: str) -> bytes:
    """What the normal browser would get at the address, without any proxy of the environment's."""
    url = urlsplit(address)
    connection = http.client.HTTPConnection(url.netloc, timeout=5)
    try:
        connection.request("GET", f"{url.path}?{url.query}")
        return connection.getresponse().read()
    finally:
        connection.close()


def text(window: Window) -> str:
    """Everything there is to read, in the web page and the terminal too."""
    words = "return document.title + '\\n' + (document.body?.innerText ?? '')"
    return "\n".join([labels(window), meters(window), *_ask_pages(window, words), terminal(window)])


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
