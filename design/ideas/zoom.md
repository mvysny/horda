# Zoom: Ctrl+= and Ctrl+-

Text bigger or smaller in a tab, as in a browser: Ctrl+= zooms in, Ctrl+- zooms out, Ctrl+0 goes
back to 100 %. For tired eyes, a small laptop screen, or a projector when showing someone the code.

## How

- The whole page, exactly as Ctrl+= in a browser: `WebKit.WebView.set_zoom_level()` scales text,
  icons and layout together. Not `WebKit.Settings.zoom_text_only`.
- One zoom for all tabs: a key in any tab changes every tab, and a new tab starts at it. Per VM
  could come later, if one zoom for all bites.
- Kept between runs in `state.json`, one number next to the boxes, ports and colours.
- The keys go into `Window._pressed`, which gets them before the page, like Alt+1. Horda takes them
  whether or not code-server uses them itself.
- Zoom in and out by the symbol typed, as browsers do: `=` or `+`, also the keypad's `+`, and `-`,
  with Shift or without. `+` needs Shift on a US keyboard, `=` needs it on a German one, so
  `_pressed`'s "Alt and nothing else" check doesn't fit these.
- Ctrl+0 by the key's place, like the digits of Alt+1: on a French keyboard the key 0 types `à`. See
  R_gtk_keys.
- Steps as in browsers, from 50 % to 300 %: 50, 67, 80, 90, 100, 110, 120, 133, 150, 170, 200, 240,
  300.
- Maybe a toast saying "120 %" for a moment, as browsers show one.
- A window test: press Ctrl+= and ask the web view its zoom level; another tab, and a new one, have
  it too.

- Only the pages zoom. The Projects tab is GTK, not a page, and stays as it is: the desktop's own
  text scale is there for it. A terminal tab could follow with `Vte.Terminal.set_font_scale()`.
- Once it works, look whether VS Code's terminal, which draws on a canvas, stays sharp when zoomed.

Not today: Ctrl and the mouse wheel.
