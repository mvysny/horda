# Research

What the things Horda stands on actually do: WebKitGTK, GTK and its compositor, code-server. About
them, never about us; a choice goes to `decisions.md`. One claim per bullet, each with where it
comes from: **[docs]**, **[src]**, **[verified <date>, <version>]** or **[unverified]**. Cite by
slug, `R_<slug>`. Checked against Fedora 45.

---

## R_webkit_code_server — Does code-server work in a WebKitGTK tab?

- Typing, `Ctrl+P`, the Markdown preview and the built-in terminal work. **[verified 2026-12-13, WebKitGTK 2.54.3, code-server 4.150.0]**
- `Ctrl+W` reaches the page and closes a file there. **[verified 2026-12-13, same]**
- A key controller on the window in the capture phase gets every key before the page does. **[verified 2026-12-13, same]**
- After `grab_focus()` on the web view, the page's cursor is where it was before the tab was left. **[verified 2026-12-13, same]**
- `?folder=<path>` in the address opens that folder. **[verified 2026-12-13, same]**
- Speed on a real screen, the clipboard, and panels of extensions: **[unverified]**

## R_webkit_bindings — Do the language bindings cope with WebKit's errors?

- Python: a `load-failed` handler gets the address and the message, and the app goes on. **[verified 2026-12-13, PyGObject 3.58.1]**
- Ruby: the process ended with a segmentation fault after a `load-failed` handler ran. **[verified 2026-12-13, ruby-gnome 4.4.0]**

## R_headless_keys — How can a test press keys without a screen?

- `mutter --headless --wayland` takes key codes through D-Bus, `org.gnome.Mutter.RemoteDesktop`, and GTK and WebKit see ordinary key presses. **[verified 2026-12-13, mutter 51.2]**
- It has no keyboard until the first key arrives, and until then no window becomes active. **[verified 2026-12-13, same]**
- GTK's Broadway backend garbles keys sent to a web page: typed text lands in the wrong order and shortcuts are lost. **[verified 2026-12-13, GTK 4.24.2]**
