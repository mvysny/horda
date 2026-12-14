# Zoom: Ctrl+= and Ctrl+-

Text bigger or smaller in a tab, as in a browser: Ctrl+= zooms in, Ctrl+- zooms out, Ctrl+0 goes
back to 100 %. For tired eyes, a small laptop screen, or a projector when showing someone the code.

## How

- `WebKit.WebView.set_zoom_level()` scales the whole page, as a browser's zoom does: text, icons and
  layout together.
- The keys go into `Window._switch`, which gets them before the page, like Alt+1.
- Zoom in and out by the symbol typed, as browsers do: `=` or `+`, also the keypad's `+`, and `-`,
  with Shift or without. `+` needs Shift on a US keyboard, `=` needs it on a German one, so
  `_switch`'s "Alt and nothing else" check doesn't fit these.
- Ctrl+0 by the key's place, like the digits of Alt+1: on a French keyboard the key 0 types `à`. See
  R_gtk_keys.
- Steps as in browsers, from 50 % to 300 %: 50, 67, 80, 90, 100, 110, 120, 133, 150, 170, 200, 240,
  300.
- Maybe a toast saying "120 %" for a moment, as browsers show one.
- A window test: press Ctrl+= and ask the web view its zoom level.

## Open questions

- `Q_which_tabs`: one zoom per tab, per VM, or for all tabs? Per VM is what a browser does, which
  remembers it per site, and each VM is a site of its own. One for all tabs is simplest and fits
  "my eyes are tired today". A new tab starts at it either way.
- `Q_kept`: remembered between runs in `state.json`, next to the ports and colours?
- `Q_code_server_keys`: does code-server use Ctrl+= and Ctrl+- itself? VS Code on the desktop zooms
  its window with them; what it does in a browser is unverified. If Horda takes them, the page never
  sees them. Try with `bin/testbed`; the answer goes into R_webkit_code_server.
- `Q_text_only`: the whole page or only the text? `WebKit.Settings` has `zoom_text_only`, but VS
  Code gives its rows a height in pixels, so bigger text might not fit them. Unverified.
- `Q_terminal_sharp`: does VS Code's terminal, which draws on a canvas, stay sharp when zoomed in
  WebKit?
- `Q_projects_tab`: does the Projects tab zoom too? It is GTK, not a page: a CSS font size on it, or
  leave it to the desktop's own text scale.
- `Q_ctrl_wheel`: Ctrl and the mouse wheel too, as in a browser? The page may use it itself.
