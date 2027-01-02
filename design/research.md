# Research

What the things Horda stands on actually do: Qt and Qt WebEngine, qtermwidget, the
compositor, code-server, ssh, virsh, fzf, lazygit; WebKitGTK, VTE and GTK, which it stood on until
`D_qt_webengine`; and what the tools nearest to Horda do, from `R_vscode_remote_ssh` on. About
them, never about us; a choice goes to `decisions.md`. One claim per bullet, each with where it
comes from: **[docs]**, **[src]**, **[verified <date>, <version>]** or **[unverified]**. Cite by
slug, `R_<slug>`. Checked against Fedora 45; the other tools against their docs on the date given,
as they change by the week.

---

## R_webkit_code_server — Does code-server work in a WebKitGTK tab?

- Typing, `Ctrl+P`, the Markdown preview and the built-in terminal work. **[verified 2026-12-13, WebKitGTK 2.54.3, code-server 4.150.0]**
- `Ctrl+W` reaches the page and closes a file there. **[verified 2026-12-13, same]**
- A key controller on the window in the capture phase gets every key before the page does. **[verified 2026-12-13, same]**
- After `grab_focus()` on the web view, the page's cursor is where it was before the tab was left. **[verified 2026-12-13, same]**
- `?folder=<path>` in the address opens that folder. **[verified 2026-12-13, same]**
- Opening another folder in the page goes to its address, `?folder=` and the path, percent-encoded but for its slashes. The page reads the address as a form's, where `+` is a space. **[src, code-server 4.150.0]**
- Posting the password to `/login?folder=<path>` logs in and goes on to that folder. Only wrong passwords count against the limit of 2 a minute. **[verified 2026-12-13, same; src]**
- After the connection was cut and came back on the same port, the page goes on with the same session, and what is typed is saved. **[verified 2026-12-13, same]**
- For a link, VS Code opens an empty window and sets its address afterwards; if no window opens, it complains. **[verified 2026-12-13, same]**
- VS Code takes WebKit for Safari by its user agent, and only there opens a link with `open()` and the address afterwards. When that gives `null`, a dialog says that the browser interrupted it, and its Open calls `open(address, "_blank", "noopener")` within the click. **[src: code-server 4.150.0, `workbench.js`, the default external opener of `BrowserWindow`]**
- Opening a folder in a new window calls `open()` with the address of code-server's page, `?folder=` and the path, and `&payload=` for what the window should do then. **[src: same, the workspace provider's `open`]**
- A link in Claude Code's chat goes to its extension, which runs in the VM, and the extension has VS Code open it with `vscode.env.openExternal`, or runs `$BROWSER` in the VM if that is set. Its "open in a new window", as for a worktree, is `vscode.openFolder` with `forceNewWindow`. **[src: anthropic.claude-code 2.1.346, `extension.js`, `webview/index.js`]**
- It compares a request's `Origin` with its `Host` only for WebSockets, its own and those of the apps it passes on, and answers 403 if they differ. `/login` doesn't compare them: the page of one VM that knows the password of another's code-server can log in there, but can't use the editor or its terminal, which need the WebSocket. **[verified 2026-12-20, code-server 4.151.0, with curl; src]**
- A host name of somebody else's that leads to `127.0.0.1` passes that comparison, as both headers have it; with the password, the login and the WebSocket work, and without it the WebSocket gets 401. **[verified 2026-12-20, same]** Whether Chromium lets a page get there by DNS rebinding: **[unverified]**
- VS Code's new look, `workbench.experimental.modernUI`, on by default, rounds a side bar's corners with `overflow: clip` and `overflow-clip-margin: border-box`; in an engine without `overflow-clip-margin`, an `@supports` rule does it with a `clip-path` instead. **[src: code-server 4.150.0, `workbench.css` and `workbench.js`]**
- WebKitGTK has no `overflow-clip-margin`: `CSS.supports` says false for `border-box` and for `0px`. **[verified 2026-12-15, WebKitGTK 2.52.6 and 2.54.3]**
- Chrome has had `overflow-clip-margin` since 90 (2021-04-13) and its `border-box` since 104 (2022-08-02); Firefox since 102 (2022-06-28) and `border-box` since 148 (2026-02-24); Safari not as of 27.3 (2026-12-14). **[docs: MDN browser-compat-data, 2026-12-15]**
- WebKit parses `overflow-clip-margin` only behind `CSSOverflowClipMarginEnabled`, a "testable" switch that is off by default; its bug, 236153, has been open since 2022-02-04. **[src: WebKit main, `UnifiedWebPreferences.yaml`, 2026-12-15; bugs.webkit.org]**
- VS Code for the Web supports the latest Chrome, Edge, Firefox and Safari, and only the latest. **[docs: code.visualstudio.com, "VS Code for the Web", 2026-12-15]**
- VS Code puts the menu of a section's header, such as the "…" of Changes in Source Control, inside the side bar, as a `position: fixed` box in a shadow root under its button. The `clip-path` cuts it at the side bar's edge, and the editor shows where the rest should be, with the GPU or without (`R_webkit_gpu`). **[verified 2026-12-15, WebKitGTK 2.52.6, code-server 4.150.0]**
- The menu of the side bar's own title, its "…", VS Code puts outside the side bar, and it shows whole. **[verified 2026-12-15, same]**
- The `@supports` rule is VS Code's own, in `src/vs/workbench/contrib/modernUI/browser/media/connectedPaneTabs.css`; none of code-server's patches touches it. Reported as https://github.com/microsoft/vscode/issues/353621. **[src: microsoft/vscode main and coder/code-server `patches/`, 2026-12-15]**
- vscode.dev does the same in WebKit: the "…" of the Explorer's Outline section is cut at the side bar's edge, and code-server's Changes menu is cut too. **[verified 2026-12-15, Playwright's WebKit 27.2, with Safari's user agent for macOS]**
- The cut is that `clip-path`'s, not WebKit's drawing: Chromium given the same `clip-path` cuts the menu too, and WebKitGTK with `"workbench.experimental.modernUI": false` shows it whole. **[verified 2026-12-15, same; Chromium through Playwright]**
- Firefox shows that menu whole. **[seen by the owner, from memory, 2026-12-15]**
- Scroll bars show up where there should be none, in a tooltip or elsewhere in the page, with the GPU or without (`R_webkit_gpu`). **[seen by the owner, 2026-12-15]** Which elements, and what in their CSS: **[unverified]**
- Speed on a real screen, the clipboard, and panels of extensions: **[unverified]**

## R_code_server_keys — Which keys does code-server take, and which does it leave alone?

- "Preferences: Open Default Keyboard Shortcuts (JSON)" lists its keys as a browser page has them, 1,157 on Linux, those of its built-in extensions too. A new file is Ctrl+Alt+N as well as Ctrl+N, as a browser would keep Ctrl+N. **[verified 2026-12-14, code-server 4.150.0 (VS Code 1.150.0) in Chromium]**
- Alt+1 to Alt+9 show the first to the ninth editor of the group, and Alt+0 the last, wherever the focus is. **[verified 2026-12-14, same]**
- Alt+F, Alt+E, Alt+S, Alt+V, Alt+G, Alt+R, Alt+T and Alt+H open its menus, File to Help, also when the menu is the compact ☰; in the editor, Alt+R switches Find to a regex instead. **[verified 2026-12-14, same]**
- In the editor, Alt+C, Alt+W, Alt+R, Alt+L and Alt+P switch Find's options: case, whole word, regex, in the selection, keep the case. The search view takes Alt+C, Alt+W, Alt+R and Alt+P too, the terminal's find the first three. **[verified 2026-12-14, same]**
- Alt+Z switches word wrap, wherever the focus is. Shift+Alt+Left and Shift+Alt+Right shrink and expand the selection in the editor, Shift+Alt+Up and Down add a cursor. **[verified 2026-12-14, same]**
- Alt+Left and Alt+Up go to the pane before, Alt+Right and Alt+Down to the pane after, only while a terminal split into panes has the focus (`terminalFocus && terminalSplitPaneActive`). Go Back and Go Forward are Ctrl+Alt+- and Ctrl+Shift+- on Linux; Alt+Left and Alt+Right only on Windows. **[src: code-server 4.150.0 (VS Code 1.150.0), `workbench.js`]**
- Alt+B, Alt+D, Alt+I, Alt+J, Alt+M, Alt+O, Alt+Q, Alt+U, Alt+X and Alt+Y do nothing; Alt+A, Alt+K and Alt+N only in the accessibility help, the keyboard-shortcuts editor and the chat. **[verified 2026-12-14, same]**
- Alt+Home and Alt+End are taken only in a list that has the focus, for its first and last item, and in a notebook's REPL. Shift+Alt+Page Up, Page Down, Home and End do nothing. **[verified 2026-12-14, same]**
- Of Shift+Alt with a letter, it takes D, F, H, I and O; with a digit, 0, 1 and 9. Of Ctrl+Shift with a letter, it leaves only Q, U and W. Of Ctrl+Alt with a letter, it takes B, N and O everywhere, C, F, G, I, R, V and Y in some places, and leaves the rest. **[verified 2026-12-14, same]**
- Ctrl+0 moves the focus to the side bar, wherever it is; Ctrl+= and Ctrl+- it leaves to the browser, which zooms with them. **[verified 2026-12-14, same]**
- In its own terminal, Alt with a letter goes to the shell and opens no menu: `terminal.integrated.allowMnemonics` is false by default. **[src: VS Code 1.150.0, `workbench.js`]**
- Whether the menus' letters change with the display language: **[unverified]**
- Ctrl+Tab and Ctrl+Shift+Tab open the group's editors by when they were used, the one before first, so that a Ctrl+Tab flips back to it; on a Mac ⌃Tab and ⌃⇧Tab, the Control key's. Ctrl+T, ⌘T on a Mac, is Go to Symbol in Workspace. **[src: code-server 4.151.0, `workbench.js`]**
- Alt+Up and Alt+Down move the line up and down in the editor, while its text has the focus (`editor.action.moveLinesUpAction`, `editor.action.moveLinesDownAction`). **[src: code-server 4.151.0 (VS Code 1.151.0), `workbench.js`]**
- On a Mac: ⌘1 to ⌘8 focus the first to the eighth editor group, and ⌘2 to ⌘8 make it if there is none, as ⌘2 splits the editor; ⌘0 focuses the side bar. ⌘⌥← and ⌘⌥→ show the editor before or after, and so do ⌘⇧[ and ⌘⇧] as second keys, which in its terminal panel show the terminal before or after. ⌥⌘T, a Mac's alone, is Close Other Editors in Group; ⌥⌘0 lays the editor groups out the other way; ⌘⌥1 to ⌘⌥9 are free. ⌥← and ⌥→ move by a word; ⌘⌥W switches whole words in the terminal's and the chat's find. **[src: code-server 4.151.0, `workbench.js`, its keybindings' `mac` keys read by command and KeyMod]**

## R_code_server_proxy — How does code-server pass on the page of an app in its machine, and what does it ask first?

- A link to `http://localhost:<port>/…` that VS Code opens becomes `/proxy/<port>/…` at code-server's own address, with the same path, query and fragment: `resolveExternalUri` puts the port into the template of the product's configuration. **[src: code-server 4.150.0, `workbench.js`]**
- In its terminals, `$BROWSER` is a script that hands the address to `code-server --openExternal`, and `VSCODE_PROXY_URI` is `http://127.0.0.1:<port>/proxy/{{port}}/`. **[verified 2026-12-15, code-server 4.150.0]**
- `/proxy/<port>/` takes its own part of the path away before the app gets it; `/absproxy/<port>/` leaves it, for an app that knows it is there. Both go to `0.0.0.0:<port>`, so to an app that listens on IPv4. **[src: same, `routes/index.js`, `routes/pathProxy.js`]**
- Without its cookie, `/proxy/<port>/` redirects to `login` with no `to=`, so the login goes on to code-server's own page and not to the app's. Deeper in, such as `/proxy/<port>/foo`, it is a plain 401. The login itself goes on to a `to=` it is given. **[verified 2026-12-15, same, with curl]** The target is lost in `self()`, which builds it from `req.baseUrl`, empty for a route on the root router. **[src: same, `http.js`]**

## R_code_server_config — What does code-server write into its config.yaml, and what if its port is taken?

- If there is no `config.yaml` as it starts, it writes one: `bind-addr: 127.0.0.1:8080`, `auth: password`, a `password` of 24 random hex digits and `cert: false`. What its command line sets doesn't go into the file. **[verified 2026-12-20, code-server 4.151.0; src, `cli.js`]**
- It never overwrites the file, not even an empty one. The file is `~/.config/code-server/config.yaml` unless `--config` or `$CODE_SERVER_CONFIG` names another. **[src, same]**
- While it listens on a port of `127.0.0.1`, a Java server that wants the port at every address gets "Address already in use". The other way round, code-server logs `listen EADDRINUSE` and ends with 1. **[verified 2026-12-20, same]**

## R_code_server_windows — How is a window of code-server told to open a file, and how does code-server say which window?

- Each window has a Unix socket in the VM, `vscode-ipc-<uuid>.sock` in `$XDG_RUNTIME_DIR` or the temp folder, of its extension host. It takes a POST of JSON whose `type` is `open`, `openExternal`, `status`, `extensionManagement` or `clipboard`; `status` answers that browsers don't support it yet. **[src: code-server 4.151.0, `extensionHostProcess.js`; verified 2026-12-20, same]**
- `{"type": "open", "fileURIs": ["file:///srv/a.py:42"], "forceReuseWindow": true, "gotoLineMode": true}` opens the file in that window at line 42, also one outside its folder, and a PNG in the image preview. The page isn't loaded anew. Names are percent-encoded; a `#` and a `%` in them work so. **[verified 2026-12-20, same, in Qt WebEngine 6.12]**
- The answer is 200 and `null` also where there is no such file, which shows nothing, and from the window of a page that is gone. **[verified 2026-12-20, same]**
- code-server has a socket of its own, `code-server-ipc.sock` in its user data folder, `~/.local/share/code-server` unless told otherwise. `GET /session?filePath=<path>` gives `{"socketPath": …}`, the window for the file; each window announces itself with `POST /add-session`, and `POST /delete-session` takes it out. An entry that is added again keeps its place. **[src: same, `out/node/vscodeSocket.js`, `extensionHostProcess.js`; verified 2026-12-20, same]**
- The window for a file is the one that announced itself last among those that have a folder whose path, with a slash after it, the file's path starts with; else the last one of all. It isn't the one with the longest such folder: for a file in `shop/.claude/worktrees/fix`, `shop`'s window if that came later. One whose socket nobody listens on is dropped then. **[src: same, `getCandidatesForFile`; verified 2026-12-20, same]**
- A window comes into that list a few seconds after its page, and stays there, its socket answering, after its page is closed: its extension host waits for the page for 3 hours, the reconnection grace time. **[verified 2026-12-20, same; the 3 hours from its log]**
- `code-server <file>` asks for the window so and posts to it; with `VSCODE_IPC_HOOK_CLI` set, as in its own terminals, it posts to that socket. It encodes no name: one with ` #1 50%` in it opened an empty editor, named as far as the `#`. **[src: same, `out/node/main.js`, `cli.js`; verified 2026-12-20, same]**
- `&payload=` in the page's address, a JSON list of pairs, `["openFile", "vscode-remote://<host>:<port><path>"]` and `["gotoLineMode", "true"]`, opens a file as the page loads, also when the login goes on there. The editors that the window had before are not there then: one with unsaved changes was gone. **[src: same, `workbench.js`; verified 2026-12-20, same]**
- VS Code's API for a page that embeds it, `commands.executeCommand`, is in `workbench.js`, which exports only `LocalStorageSecretStorageProvider`. **[src: same]**
- In a folder that isn't trusted, "Restricted Mode", it opens a file from outside without a question. In a trusted one: **[unverified]**

## R_webkit_new_windows — What becomes of the windows that a page opens?

- WebKit emits `create` only during a key press or a click, but then for every `window.open()`: three in one `keydown` handler made three windows. **[verified 2026-12-14, WebKitGTK 2.54.3]**
- A `setTimeout` that the page sets while it handles the key counts as the key: a window it opens 300 ms later is let through, one 1.5 s later isn't. **[verified 2026-12-14, same]** Whether the limit is one second, and what else counts as the key, such as an answer from the server: **[unverified]**
- With the setting `javascript-can-open-windows-automatically`, WebKit emits `create` for every `window.open()`, also one long after any key or click. **[verified 2026-12-14, same]**
- If the handler of `create` returns no view, the page's `window.open()` gets `null`. **[verified 2026-12-14, same]**
- A view that `create` got and that no widget holds stays usable after `try_close()`: the page can go on giving it addresses, and each is a navigation to decide. **[verified 2026-12-14, same]**
- After `run_dispose()` on that view, `closed` is true for the page that opened it. **[verified 2026-12-14, same]**
- `terminate_web_process()` ends the page at once and emits `web-process-terminated` with `TERMINATED_BY_API`. **[docs]**

## R_webkit_downloads — What becomes of a page when it downloads a file?

- A link with `download` starts a download, and the page's own load goes on unharmed. **[verified 2026-12-14, WebKitGTK 2.54.3]**
- An address the page goes to whose answer is `Content-Disposition: attachment` starts a download too, and then the page's load fails with `PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE`, "Frame load interrupted". The page that was there stays and goes on working. **[verified 2026-12-14, same]**

## R_webkit_network — Can a WebKitGTK page reach its server other than over TCP?

- `WebKit.NetworkSession` takes proxy settings, a policy for TLS errors, tracking prevention, memory pressure settings and whether to keep credentials, and nothing that gives it a socket or a way to connect. No name in the WebKit namespace mentions a socket. **[verified 2026-12-15, WebKitGTK 2.54.3, by introspection]**
- A proxy is a URI for each scheme (`NetworkProxySettings.add_proxy_for_scheme`), and GIO reaches it at a `GProxyAddress`, which is a `GInetSocketAddress`: over TCP. **[verified 2026-12-15, same, GLib of Fedora 45]**
- libsoup 3 connects over any `GSocketConnectable`, a Unix socket too, with `SoupSession:remote-connectable`, but WebKit gives the app no way to its session. **[verified 2026-12-15, libsoup 3.8.1, by introspection]**
- `WebContext.register_uri_scheme` hands the app every request for a scheme of its own, with the method, headers and body, and the app answers with a status, headers and data. **[verified 2026-12-15, WebKitGTK 2.54.3, by introspection]** A WebSocket opens only to `ws:`, `wss:`, `http:` or `https:`. **[docs: WHATWG WebSockets Standard]**
- code-server's workbench talks to its server over a WebSocket. **[src: code-server 4.150.0, `routes/vscode.js`]**
- ssh's `-L` listens on a Unix socket when it is given a path instead of a port. **[docs: ssh(1)]**

## R_webkit_zoom — What does WebKit's zoom do to a page, and what else scales it?

- `set_zoom_level()` zooms as a browser does: the page's `devicePixelRatio` becomes the zoom, and its `innerWidth` shrinks by it. **[verified 2026-12-14, WebKitGTK 2.54.3]**
- The zoom holds for every page the view loads, also one set before the first, and after the page crashed and a new web process took over. **[verified 2026-12-14, same]**
- WebKitGTK scales every page by the font's DPI over 96, as GTK's `gtk-xft-dpi` gives it. `get_zoom_level()` is the page's zoom divided by that, and `set_zoom_level()` multiplies by it. **[src: `WebKitWebViewBase.cpp` `refreshInternalScaling` and `WebKitWebView.cpp`, WebKit main]**
- Without `gtk-xft-dpi`, which GNOME's settings daemon sets and `mutter --headless` doesn't, every web view after the first in the process has a zoom of NaN. Its page has a `devicePixelRatio` of Infinity and an `innerWidth` of 0, and `set_zoom_level()` changes nothing. Setting `gtk-xft-dpi` to 96 × 1024 before the first view fixes it. **[verified 2026-12-14, WebKitGTK 2.54.3, mutter 51.2]**
- mutter's virtual monitor is 0 × 0 mm, so a DPI taken from the screen would be infinite. Whether that is where WebKit's Infinity comes from: **[unverified]**

## R_webkit_gpu — Can WebKitGTK draw a page without the GPU?

- The setting `hardware-acceleration-policy` takes `ALWAYS`, the default, and `NEVER`; it isn't marked deprecated. **[verified 2026-12-15, WebKitGTK 2.54.3, by introspection]**
- With `NEVER`, a page loads, runs its script and gets the keys, under `mutter --headless` with no GPU. **[verified 2026-12-15, WebKitGTK 2.54.3, mutter 51.2]**
- With `NEVER`, a menu that opens from code-server's side bar is cut off as with `ALWAYS`: VS Code's CSS cuts it, not the drawing, see `R_webkit_code_server`. **[seen by the owner on their GPU, 2026-12-15; verified 2026-12-15, WebKitGTK 2.52.6 under Xvfb]**
- With `ALWAYS`, `GPUReclaim` reached about 7 GB in two hours of Horda without a suspend. With `NEVER`, in a code tab with three Claude Code chats, `GPUActive` was 252 MiB and `GPUReclaim` 27 MiB, and code-server's page felt quicker, with no stutter and no slowing down. GTK, the kernel and the laptop stayed the same, so it is WebKit's GPU drawing that fills TTM's pool (`R_gpu_memory`). How long the second run was: not noted. **[seen by the owner on a Radeon 890M, 2026-12-15]**
- With `ALWAYS`, Horda's largest web process held 1014 MiB of GPU buffers, GTT and VRAM together, more than GNOME Shell's 804; Horda's own process, where GTK draws the window and the terminals, held 95. **[seen by the owner, 2026-12-15, from each process's `fdinfo`]**
- With `ALWAYS`, a click on a link in the Claude Code extension's view, in code-server, scrolled the view to some other place instead of opening the link; with `NEVER` it didn't. **[seen by the owner on a Radeon 890M, 2026-12-15]**
- Whether a change reaches a page that is already running: **[unverified]**

## R_webkit_sandbox — When does WebKit put a page in bubblewrap, and what if bubblewrap can't run?

- Outside Flatpak and Snap, a page's process starts in `bwrap`, behind an `xdg-dbus-proxy` that starts in `bwrap` too. **[src: `UIProcess/Launcher/glib/ProcessLauncherGLib.cpp`, webkitgtk-2.54.3]**
- Only when `/run/.containerenv` exists, which podman makes, does WebKit first try `bwrap --ro-bind / / --proc /proc --dev /dev --unshare-all true`; if that fails, it says "Bubblewrap does not work inside of this container, sandboxing will be disabled." and starts pages without it. **[src: `WTF/wtf/glib/Sandbox.cpp`, same]**
- A sandbox that fails to start is a `g_error`: the whole process aborts in the call that loads the first page, with no signal or error to handle. Seen as "Failed to fully launch dbus-proxy: Child process exited with code 1". **[src: `XDGDBusProxy.cpp`; verified 2026-12-14, WebKitGTK 2.54.3]**
- In a Docker container without options, as on GitHub's `ubuntu-26.04` runner, Docker makes no `/run/.containerenv`. So WebKit skips that check, bwrap can't make its namespaces, and the first `load_html` aborts. **[verified 2026-12-14, Docker API 1.54]**
- In Docker with `--privileged`, pages start in bwrap. Then the process that runs a page isn't a child of the app; `bwrap` is. **[verified 2026-12-14, GitHub's `ubuntu-26.04` runner]**
- In rootless podman on an Ubuntu 26.04 host, the check fails inside the tests even with `--privileged` ("No permissions to create a new namespace"), though the same command succeeds from a shell there. So pages run without the sandbox. Why: **[unverified]**
- `WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS` set to anything but `0` starts pages without the sandbox, and without the check. **[src: `UIProcess/glib/WebProcessPoolGLib.cpp`, webkitgtk-2.54.3]**

## R_webkit_bindings — Do the language bindings cope with WebKit's errors?

- Python: a `load-failed` handler gets the address and the message, and the app goes on. **[verified 2026-12-13, PyGObject 3.58.1]**
- Ruby: the process ended with a segmentation fault after a `load-failed` handler ran. **[verified 2026-12-13, ruby-gnome 4.4.0]**

## R_qt_webengine — What does Qt's web view, Chromium inside, take and do in place of WebKitGTK?

- Drawn with the GPU, code-server's pages are quicker than in WebKitGTK with the GPU or without, and the GPU's memory stays small, where with WebKitGTK drawing with the GPU it passed 8 GB (`R_webkit_gpu`). **[seen by the owner, 2026-12-17]**
- The "…" menus of the side bar's sections, as of Changes in Source Control, show whole, and the scroll bars that WebKitGTK showed where there should be none are gone (`R_webkit_code_server`). **[seen by the owner, 2026-12-17]**

- GTK 4 has no widget that shows another toolkit's window: GtkSocket and GtkPlug, which did it over X11's XEmbed, are gone. **[docs: GTK 4 migration guide]** Wayland has no protocol for one client to show its surface in another's window; xdg-foreign only ties a dialog to another client's window. **[docs: wayland-protocols]**
- Fedora 45 packages Qt WebEngine for Python as `python3-pyside6`, with `QtWebEngineWidgets` and type stubs, and `python3-pyqt6-webengine`; Ubuntu 26.04 as `python3-pyside6.qtwebenginewidgets` and `python3-pyqt6.qtwebengine`. **[verified 2026-12-15, by `dnf repoquery` and `apt-cache`]**
- qutebrowser, a browser built on PyQt6's WebEngine, is packaged in both. **[verified 2026-12-15, same]**
- qtermwidget, Qt's terminal widget, is packaged in both as a C++ library only: neither packages the Python bindings that its source can build with sip. **[verified 2026-12-15, same; docs: qtermwidget's README]**
- Ruby: neither distribution packages a binding for Qt. `ruby-qt6` on RubyGems, one maintainer's, has gems for Qt WebEngine's core and widgets, built against the system's Qt 6 with Rice; 6.3.0 came out on 2026-07-21. Nothing binds qtermwidget for Ruby. **[verified 2026-12-15, rubygems.org, the project's GitHub, `dnf repoquery`, `apt-cache`]**
- Fedora 45's Qt WebEngine 6.140.0 is Chromium 140 by its user agent, `Chrome/140.0.0.0`; Ubuntu 26.04's, with PySide6 6.10.2, is Chromium 134. **[verified 2026-12-15, `rpm -q`, `navigator.userAgent`]**
- On Linux Qt's event loop is GLib's: the dispatcher is `QPAEventDispatcherGlib`, under Wayland and offscreen alike, and GLib's timeouts and Gio's subprocesses call back in a Qt app that runs no GLib loop of its own. `QT_NO_GLIB` would turn that off. **[verified 2026-12-15, Qt 6.12.1, PySide6 6.12.1]**
- With `QT_NO_GLIB=1` the dispatcher is Qt's own, `QUnixEventDispatcherQPA`, on Wayland too, and Qt WebEngine loads a page and runs its script as on GLib's. **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless]**
- `QTimer.singleShot(0, context, call)`, from a Python thread that runs no loop of Qt's, calls `call` on the loop of the context's thread: the main one, for a `QObject` made there. **[verified 2026-12-20, PySide6 6.10.2 and 6.12.1]**
- An application-wide event filter written in Python, `QApplication.installEventFilter`, crashes PySide as soon as a `QWebEngineView` takes the focus: the filter is handed Qt Quick's own objects inside Qt WebEngine, and PySide, making a wrapper for one, sets a property on it, which sends the filter another event. **[verified 2026-12-15, PySide6 6.12.1, a segfault in `__dynamic_cast` under `PySide::getWrapperForQObject`]**
- A filter on a window's `QWindow` gets every key and click of the window before its widgets do, also those that go on to a web page, and can keep them from the page. **[verified 2026-12-15, Qt 6.12.1, mutter 51.2]**
- The first `QWebEngineView` in a widget window makes Qt destroy the window's `QWindow` and make another, the window hidden and shown again, with `WinIdChange` in between: a filter on the old one is gone. A `QRhiWidget` in the window before it is first shown, hidden, or `QT_WIDGETS_RHI=1`, keeps the first one. **[verified 2026-12-15, Qt 6.12.1]**
- With `JavascriptCanOpenWindows` off, `open()` gets a window, through `QWebEnginePage.createWindow`, only within the few seconds after a key or a click in the page, Chromium's user activation, once for each; otherwise `null`. **[verified 2026-12-15, Qt WebEngine 6.140.0, Horda's tests of D_links]**
- A `QWebEngineProfile` keeps its data in the folders given to `QWebEngineProfileBuilder`; downloads come to its `downloadRequested`, whose `page()` says from which page, and `cancel()` refuses them. **[verified 2026-12-15, same]**
- Deleting the last `QWebEnginePage` of a renderer process ends that process. **[verified 2026-12-15, same]**
- What a page's console gets as a warning or an error, Qt logs in its category `js`, unless the app overrides `javaScriptConsoleMessage`; a `console.log` isn't shown. It goes to stderr as `js: …` if that is a terminal or `QT_FORCE_STDERR_LOGGING=1` is set, otherwise to the journal. On stderr it comes as the page wrote it, a terminal's escape sequences too. **[verified 2026-12-18, Qt WebEngine 6.140.0, Qt 6.12.1, Fedora 45; that a terminal is enough: seen by the owner]**
- "An iframe which has both allow-scripts and allow-same-origin for its sandbox attribute can escape its sandboxing." is Chromium's warning about an iframe of the page's own origin, whose script could take the attribute off; for one of another origin it doesn't come. **[verified 2026-12-18, same]** code-server gives both to the iframe of each webview, an extension's panel, and serves it from its own address. **[src: code-server 4.151.0, `workbench.js`, `_createElement`, and `server-main.js`, `webviewEndpoint`]**
- mutter refuses a popup's keyboard grab, answering `popup_done` at once, if its serial is that of a key that is up again by the time the grab comes; Qt asks with the serial of the last key pressed. A menu that a key opens, while the window is busy for as long as the key is held, doesn't open. **[verified 2026-12-15, mutter 51.2, Qt 6.12.1, `WAYLAND_DEBUG`]**
- A `QMenu` closes at a press of Alt on its own, as a menu bar's menu does. **[verified 2026-12-15, Qt 6.12.1]**
- Once a `QMenu` over a window closes, Qt's focus widget is in the window, and the window is active, as it stayed while the menu was open; mutter gives the window's surface the keys a moment later, up to milliseconds under load, and `QGuiApplication.focusWindow()` turns to the window only then. A key sent in between doesn't reach the window. **[verified 2026-12-15, mutter 51.2, Qt 6.12.1, `focusWindowChanged` over 100 closings; the keys lost in Horda's tests]**
- **A popup that closes before `focusWindow()` turned to it may leave the window without the keyboard for good:** mutter gives the window the keys back, and `focusWindow()` stays None, until something else moves the focus. On `wl_display.sync`'s answer, `QWaylandDisplay::handleWaylandSync` queues the change of focus only if the new window isn't `focusWindow()`, which is still the window from before the popup while an earlier change, to none, waits in Qt's queue: so the change back to the window is left out, and the one to none is carried out. **[src: `qwaylanddisplay.cpp`, qtwayland v6.11.3 and qtbase v6.12.1; verified 2026-12-26, mutter 51.2, Qt 6.12.1, `WAYLAND_DEBUG`: in 6 of 18 runs of the menu's tests, nine side by side on 6 cores, and in none of 27 once the menu waited for `focusWindow()`]** Qt's `dev` no longer does so when a window gets the focus, since ec53b5fd7e of 2026-11-12, "wayland: Report window activation immediately"; its branches 6.11 and 6.12 don't have that on 2026-12-26. **[src]** Whether it is enough: **[unverified]**
- `shiboken6.wrapInstance` gives whatever Python object is registered at the address, also one whose C++ object is gone, without a look at whether it is valid; `shiboken6.invalidate` takes an object that Python didn't make out of that register. **[src: pyside-setup v6.11.3, `shibokenmodule.cpp`, `basewrapper.cpp`; verified 2026-12-26, PySide 6.11.3 and 6.12.1, Horda's test with such an object]**
- **After `findChildren`, PySide takes the widget that was asked for the owner of all that it gave.** An object that `wrapInstance` made, which was its parent's before, then stays valid to PySide once Qt deleted its widget, for as long as the new owner lives; of the other calls tried, such as `childAt`, `focusWidget`, `focusProxy` and `window`, none does that. A new widget at or near that address may then get the old object, and a call on it crashes, as in `QWidget::setFocusPolicy`. **[verified 2026-12-31, PySide 6.12.1: terminals opened and closed in a window asked for its widgets each time failed in both of two runs, one by that segfault, and with the object invalidated on `destroyed` went through 1500 turns, twice]**
- **PySide may crash as Qt deletes an object that Python made and no longer holds,** such as a `QObject` with a parent after `deleteLater()`, or the `QTimer` of a `QTimer.singleShot` with more than 0 ms; with 0 ms there is no such timer: SIGSEGV in `Shiboken::BindingManager::releaseWrapper`, called by `Shiboken::Object::destroy` out of `~QObjectWrapper` or `~QTimerWrapper`. `destroy` gives up the last reference to the Python object, which frees it, and then uses it if another wrapper is registered at the C++ object's address: one that was left over, of an object that Qt deleted without PySide hearing of it, as a table's items. An object that Python still holds is safe. **[src: pyside-setup v6.11.3, `basewrapper.cpp`, `bindingmanager.cpp`, `glue/qtcore.cpp`, whose `destroy` does the same in v6.12.1 and `dev`; verified 2026-12-30, PySide 6.11.3 and 6.12.1, with the script in `U_pyside_freed_wrapper`, which doesn't crash if Python holds the objects; the backtraces of CI's crashes on the Flatpak's libraries, a timer's on 2026-12-26 and a `QObject`'s on 2026-12-30]** By chance it is rare: 3 times in some 200 runs of many tests that called `singleShot` every 5 ms, and twice in some 250 runs of the menu's tests, on 2026-12-30.
- A tooltip is shown as markup if it starts like some, a tag Qt knows before the first line break, as a folder named `<u>shop` does; `setToolTip` has no switch for plain text. **[verified 2026-12-15, Qt 6.12.1, Horda's tests]**
- Qt's Wayland asks for the focus for a window, as `requestActivate` asks or as the window is first shown, with the token in `XDG_ACTIVATION_TOKEN` if it is set, and then unsets it; without one, it asks the compositor for a token of its own, with the serial of the last input it had. **[src: qtbase v6.12.1, `qwaylandxdgshell.cpp`, `QWaylandXdgSurface::requestActivate`]**
- It asks for that token from `QGuiApplication.focusWindow()`'s surface, or from the new window's own if there is no focus window. Qt 6.10.2 doesn't check that the focus window still has a platform window, and crashes in `QWaylandWindow::shellSurface` if it has none. qtbase's b2875708c2, "Client: Fix potential null dereference", picked to 6.10 and 6.11, fixed it: 6.12.1 has the fix, and Ubuntu 26.04's 6.10.2 doesn't. **[src: qtbase v6.10.2 and v6.12.1, same, and the commit]** **[verified 2026-12-17, Qt 6.10.2, mutter 50.1: a dialog that Alt+T's menu opened crashed so, once in 18 runs of `tests/python/test_action_menu.py` on two CPUs]**
- A dialog shown from a timer of 0 ms, set as a `QMenu` over the window hid, comes while `focusWindow()` is none: in 20 openings of 20. **[verified 2026-12-17, same]**
- mutter gives the focus to a window that asks with the token of a start made from another app's window, as GTK's launch context makes one; asking with a token of its own while another app's window has the focus, it gets none. **[verified 2026-12-15, mutter 51.2 headless, Qt 6.12.1, GTK 4.24.2]**

## R_qt_webengine_sandbox — What of Chromium runs in the app's own process, and what sandbox does a page get?

- Chromium's browser side runs in the app's own process, as threads of it: its network service too, as Qt turns on `NetworkServiceInProcess2`, and the GPU's work, in a thread whose name begins `Chrome_InProcGp`. **[verified 2026-12-17, Qt WebEngine 6.10.2 on Ubuntu 26.04 and 6.140.0 on Fedora 45, the process's threads and its children's command lines]**
- A page runs in a process of its own, `QtWebEngineProcess --type=renderer`, started through Chromium's zygote: the app's user without capabilities, with seccomp's filters (`Seccomp: 2`) and `NoNewPrivs`. **[verified 2026-12-17, same]**
- `QWebEnginePage.renderProcessPid()` is 0 as a page's first load starts, and the page's process once the load ended; `renderProcessPidChanged` didn't come. **[verified 2026-12-17, PySide6 6.10.2]**
- A later page's load may start in a process that Chromium had ready, whose pid it gives already: that process may not have seccomp's filters on yet, which it has once the load ended. **[verified 2026-12-17, Qt WebEngine 6.10.2, Horda's test of the check, 1 run in about 20]**
- On Fedora 45 a page's process has a user, a PID and a network namespace of its own, and its root in an empty folder; `chrome://sandbox` says "Layer 1 Sandbox: Namespace" and "You are adequately sandboxed." **[verified 2026-12-17, Qt WebEngine 6.140.0, the Fedora 45 VM with SELinux enforcing, as a user]**
- On Ubuntu 26.04 a page's process shares the app's namespaces and root: `chrome://sandbox` says "Layer 1 Sandbox: None", no PID or network namespaces, the seccomp sandbox yes, and "You are NOT adequately sandboxed." **[verified 2026-12-17, Qt WebEngine 6.10.2, on the dev machine and in the Ubuntu VM]**
- That is AppArmor: Ubuntu sets `kernel.apparmor_restrict_unprivileged_userns` to 1, and it is the app's own process, `python3`, that makes the namespaces. AppArmor moves it to the profile `unprivileged_userns`, "Userns create - transitioning profile", and denies it `sys_admin` there. The profile Ubuntu ships for `QtWebEngineProcess`, unconfined with `userns`, isn't the process that makes them. **[verified 2026-12-17, the kernel's log on the dev machine; `/etc/apparmor.d/QtWebEngineProcess` of Ubuntu 26.04's apparmor]**
- A profile with `flags=(unconfined)` and `userns,`, for the path of the script that starts the app, brings the namespaces back when the script is run by that path: "Namespace", "adequately sandboxed". Run as `python3 <script>`, the profile isn't attached, and they are gone again. **[verified 2026-12-17, the Ubuntu VM, the profile loaded with `apparmor_parser -r`]**
- Chromium refuses to start as root with its sandbox: "Running as root without --no-sandbox is not supported". `QTWEBENGINE_DISABLE_SANDBOX=1` turns it off. **[verified 2026-12-15, Qt WebEngine 6.140.0 in podman as root]**

## R_qt_webengine_updates — How quickly do Chromium's security fixes reach Qt WebEngine, and from it Fedora and Ubuntu, and how quickly did WebKitGTK's?

- Qt WebEngine stays on one Chromium and brings Chrome's security fixes back to it: "Security patches are backported from the most recent Chrome releases, to all supported versions." Each release names its Chromium and the Chrome release its fixes reach. **[docs: wiki.qt.io, QtWebEngine/ChromiumVersions, edited 2026-12-09]**
- A running Qt WebEngine says both: `qWebEngineChromiumVersion()` and `qWebEngineChromiumSecurityPatchVersion()` in `QtWebEngineCore`. **[verified 2026-12-17, PySide6 6.10.2 and 6.12.1]**
- From Qt 6.12 on, Qt WebEngine is released apart from Qt and numbered 6.<Chromium>.<patch>: 6.140.0 is Chromium 140, as Qt 6.11 was, and works with Qt 6.8 and later. A new Chromium comes about every three months, each maintained until the next; patch releases come mainly for Chromium's security fixes; new ones are made for the current Qt LTS only. **[docs: Qt blog, "Qt WebEngine Separate Release", 2026-09-24, and "New release cadence for Qt WebEngine and Qt PDF", 2026-11-13; wiki.qt.io, same]**
- Qt gives no target for how soon a fix reaches a release. In 2023 it said that a critical fix outside its release window speeds up the next patch release, so that it comes out before the fix's details go public. **[docs: same posts; Qt blog, "Putting Updates of Chromium in Qt WebEngine on a Timeline", 2023-07-17]**
- The releases of 2026, with the day each came out and the Chrome release its fixes reach: 6.10.2 on 2026-01-28, Chrome 144.0.7559.96 of 2026-01-20; 6.10.3 on 2026-04-02, 146.0.7680.164 of 2026-03-23, the last 6.10. **[docs: wiki.qt.io, same; download.qt.io's folders; chromiumdash's stable releases]**
- 6.11.0 on 2026-03-20, Chrome 146.0.7680.80 of 2026-03-14; 6.11.1 on 2026-05-12, 148.0.7778.96 of 2026-05-05; 6.11.2 on 2026-08-18, 151.0.7922.71 of 2026-07-29; 6.11.3 on 2026-10-26, 155.0.8059.85 of 2026-10-15. **[docs: same]**
- 6.140.0 on 2026-11-13, Chrome 157.0.8103.50 of 2026-11-09; 6.140.1 on 2026-12-15, 158.0.8127.107 of 2026-12-01 "and later". **[docs: same]**
- So a release has Chrome's fixes of 4 to 20 days before it, and a fix that comes just after waits for the next release, which came after 53, 98, 69, 18 and 32 days in 2026. The longest wait: a fix Chrome released on 2026-05-06 waited 104 days, for 6.11.2. **[docs: same, counted]**
- Chrome's major versions came every four weeks until 151 and about every two weeks from 152, on 2026-08-25, on: a gap counted in versions has doubled. **[docs: chromiumdash's stable releases, 2026-12-17]**
- Qt publishes an advisory for each Chrome release that touches Qt WebEngine, some weeks after the Qt release that fixes it. Chrome 156's, of 2026-12-07, has 93 CVEs, 11 critical, in Qt 6.9.0 to 6.11.3 and in 6.8 up to 6.8.9; their fixes are in Qt WebEngine 6.140.0 and in Qt 6.8.10, a "commercial LTS". No advisory names a 6.10 release. **[docs: qt.io/blog/tag/security-advisory, 2026-12-17]**
- Fedora brings each Qt release to its releases: 6.10.2 to Fedora 43 after 27 days; 6.10.3 to 43 after 7 and to 44 after 23; 6.11.1 to 44 after 5; 6.11.2 to 44 after 15; 6.11.3 to 44 after 47. **[docs: Bodhi, qt6-qtwebengine's updates, 2026-12-17]**
- Fedora 45, out on 2026-11-03 with 6.11.2, never got 6.11.3: it got 6.140.0 with Qt 6.12.1 on 2026-12-12, 29 days after Qt, and 6.140.1 has been in `updates-testing` since 2026-12-16. **[docs: same; Fedora 45's schedule]**
- So in 2026 a fix of Chrome's reached the current Fedora between 33 days later, Chrome 157.0.8103.50 in Fedora 45, and 135 days later, a fix of 2026-07-30 in Fedora 44 and 45, both on 2026-12-12. **[docs: same, counted]**
- Fedora 45's Qt WebEngine is Chromium 140.0.7339.264 with Chrome's fixes up to 157.0.8103.50. **[verified 2026-12-17, qt6-qtwebengine-6.140.0-2.fc45]**
- Ubuntu 26.04's Qt WebEngine, the source package `qt6-webengine`, is in `universe`: 6.10.2+dfsg-1, taken from Debian unchanged, published on 2026-02-28 and never since in `resolute-updates` or `resolute-security`. **[verified 2026-12-17, `apt-cache policy`; Launchpad's publishing history]**
- It is Chromium 134.0.6998.208 with Chrome's fixes up to 144.0.7559.96, of 2026-01-20. **[verified 2026-12-17, PySide6 6.10.2]**
- Ubuntu's later releases got newer ones: 26.10 has 6.11.2, since 2026-09-22, and 27.04 has 6.140.0 in `proposed` since 2026-12-07. **[docs: Launchpad's publishing history]**
- No PPA has a Qt WebEngine newer than 26.04's for 26.04. Launchpad's search of Ubuntu's PPAs for "webengine" finds two with `qt6-webengine`: `~xypron/qt6-webengine`, 6.10.2 for 26.10, and `~savoury1/qt-6-2`, 6.2.4 for 22.04 and older; Kubuntu's `backports` has no Qt for 26.04. The search goes by a PPA's name and description, so one named otherwise could be missed. **[verified 2026-12-17, Launchpad's API and its PPA search]**
- An LTS release of Ubuntu gets security fixes for 5 years for the packages in `main`; for those in `universe`, only through Ubuntu Pro's Expanded Security Maintenance. **[docs: ubuntu.com/about/release-cycle, 2026-12-17]**
- Ubuntu's CVE tracker puts Chromium's CVEs under `chromium-browser` alone: CVE-2026-106347 and CVE-2026-76024, critical to Qt and in Qt 6.9.0 to 6.11.3 by its advisories, name no `qt6-webengine`. The tracker's 8 CVEs for `qt6-webengine` are none of them Chromium's. **[verified 2026-12-17, ubuntu.com/security/cves.json; docs: ubuntu.com/security/cves?package=qt6-webengine]**
- Debian 13 gives security support to webkit2gtk and not to Qt WebEngine: "applications using qtwebengine (source packages qtwebengine-opensource-src and qt6-webengine) are not". **[docs: Debian 13 release notes, 5.2.3.1]**
- WebKitGTK's stable releases: 2.52.0 on 2026-03-18 up to 2.52.6 on 2026-08-19, then 2.54.0 on 2026-09-16 up to 2.54.5 on 2026-12-14. Its advisories of 2026 fix 16 CVEs in 2.52.4, 23 in 2.52.5, 7 in 2.52.6, over 200 in 2.54.0 and 24 in 2.54.3. **[docs: webkitgtk.org/security.html, WSA-2026-0003 to -0007, and its releases folder]**
- Most of 2.54.0's CVEs are in Skia and ANGLE, which WebKit takes from Chromium, each fixed in a release of Chrome. **[docs: WSA-2026-0006]**
- How long WebKitGTK trails Apple's own release of a fix: none of 2026's advisories gives Apple's date. **[unverified]**
- Fedora brought 2.54.2 to Fedora 45 after 8 days and to 44 after 4, and 2.54.3 to 45 after 8. **[docs: Bodhi, webkitgtk's updates, 2026-12-17]**
- Ubuntu 26.04's webkit2gtk is in `main`. `resolute-security` brought 2.52.3 after 20 days and 2.52.6 after 12; 2.52.4 and 2.52.5 it skipped, so their fixes came 91 and 53 days late. As of 2026-12-17 it has no 2.54, 92 days after 2.54.0. **[verified 2026-12-17, `apt-cache policy`; Launchpad's publishing history]**

## R_qt_menus — Does a `QToolButton` wait while its menu is open?

- `QToolButton.showMenu()` runs the menu in a loop of its own, `QMenu.exec()`, and returns once the menu closed: 0.53 s and 0.48 s for a menu that a timer closed after 0.5 s. **[verified 2026-12-17, Qt 6.10.2 and 6.12.1, offscreen]**
- Space on a button whose menu opens at once (`InstantPopup`): in Qt 6.10.2 the key's `keyPressEvent` runs that loop, and returns only once the menu closed, 0.53 s; in 6.12.1 it returns at once, 0.01 s. A test that holds Space until the menu shows, in a loop of its own, then waits under the menu's loop, which waits for the test's next key. **[verified 2026-12-17, same, and the C stack of the test that hung on Ubuntu 26.04]**
- `QMenu.popup()` shows the menu and returns at once. **[docs]**

## R_qt_process — What does `QProcess` do with a program's stdin, its signals, its files and its end?

- With `setStandardInputFile`, Qt opens the file in the app's own process, before the child runs the program: `strace -f` showed the `openat` in the parent, and `cat` read a file removed as soon as `start()` returned. **[verified 2026-12-20, Qt 6.10.2]**
- A program that isn't there: `errorOccurred(FailedToStart)` comes after `start()` returned, with "Child process set up failed: execve: No such file or directory", and no `finished`. **[verified 2026-12-20, same]**
- Qt sets SIGPIPE back to its default in the child even without flags; `ResetSignalHandlers` sets back the others too, among them SIGXFSZ, which Python ignores. GLib's spawn set back SIGPIPE, not SIGXFSZ. **[verified 2026-12-20, Qt 6.10.2 and 6.12.1, GLib 2.88.0]**
- `CloseFileDescriptors` closes in the child every file above stderr, inheritable or not. **[verified 2026-12-20, same]**
- A `QProcess` that Python collects while its program runs kills the program and waits for it. **[docs: `QProcess::~QProcess`]** At the interpreter's end it emits `finished` as it goes, into a slot of Python's that finds it half gone: "Internal C++ object (PySide6.QtCore.QProcess) already deleted". **[verified 2026-12-20, PySide6 6.10.2]**

## R_qt_standard_paths — Does `QStandardPaths` give GLib's folders?

- With the XDG variables set, and with them unset, it gives GLib's state, data and cache folders, and Downloads as `user-dirs.dirs` names it; with `XDG_RUNTIME_DIR` set, the same runtime folder. **[verified 2026-12-20, Qt 6.10.2, GLib 2.88.0]**
- Without `XDG_RUNTIME_DIR` its runtime folder is `/tmp/runtime-$USER`, which it makes, where GLib's is the cache folder; with no `user-dirs.dirs`, its Downloads is `~/Downloads`, there or not, where GLib names none. **[verified 2026-12-20, same]**
- `GenericStateLocation` came with Qt 6.7. **[docs]**

## R_qt_open_url — What does `QDesktopServices.openUrl` do with a web address on Linux, and does the browser come to the front?

- Outside a Flatpak or a Snap it starts a program with the address as its one argument: `DEFAULT_BROWSER` if that is set before the first link, else `xdg-open`, which on GNOME handed it to the browser's desktop entry. **[verified 2026-12-20, Qt 6.10.2, xdg-utils 1.2.1, Ubuntu 26.04: a stand-in for `xdg-open` on the PATH, and Horda's tests with `DEFAULT_BROWSER`]**
- It asks the compositor for an xdg-activation token for its focused window, and starts the program with the token in `XDG_ACTIVATION_TOKEN`, which reached the browser. A browser already running, whose second start hands the token to its window, came to the front; started by `gio open` from Horda, without a token, it stayed behind. A browser not yet running got the focus either way, as mutter focuses a new window. **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless, GLib 2.88.0, xdg-utils 1.2.1: a stand-in browser, one instance per session, three rounds alike]**
- It finds the program once, by its whole path, and keeps it for the process: once that program was gone, with another first on the PATH, it still answered `True` and nothing opened; `DEFAULT_BROWSER` set by then changed nothing. **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless]**
- `True` says only that it has a program to start, which it starts later, once the compositor answered for the token; whether the browser opened the address it never learns. The offscreen platform opens nothing, and answers `False`. **[verified 2026-12-20, same]**

## R_qt_fonts — Which fixed font does Qt give on GNOME, and does it follow GNOME's monospace font?

- On GNOME Qt loads its gtk3 theme where `qt6-gtk-platformtheme` is installed, and `xdgdesktopportal` loads gtk3 too. **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless, Ubuntu 26.04: `libqgtk3` and `libgtk-3` among the process's maps]**
- `QFontDatabase.systemFont(FixedFont)` never follows GNOME's `monospace-font-name`: with it at Liberation Mono 17 and `font-name` at Ubuntu Sans 12, it was the family `monospace`, fontconfig's alias, DejaVu Sans Mono there, at 12 pt under gtk3 and `xdgdesktopportal`, and at 9 pt under Qt's own `gnome` theme, whatever GNOME said. A portal running changed nothing. **[verified 2026-12-20, same]**
- The portal has it: `org.freedesktop.portal.Settings.ReadOne("org.gnome.desktop.interface", "monospace-font-name")` gave `'Liberation Mono 17'`. **[verified 2026-12-20, same, xdg-desktop-portal-gnome 50.0 and xdg-desktop-portal-gtk 1.15.3]**

## R_qt_style_sheets — What does a style sheet do to the palette of a widget, and of its children?

- Under the gtk3 theme, a `QFrame` whose style sheet gives it a background has `#636363` as its own text colour once it is shown, where the application's palette, a plain `QFrame`'s and a `QLabel`'s inside that frame have `#000000`. Under the offscreen platform's own theme it stays `#000000`. **[verified 2026-12-21, Qt 6.10.2, PySide6 6.10.2, offscreen, Ubuntu 26.04]**
- A label's text colour, set with `setPalette` inside a frame with a style sheet after the label's parent got a new style sheet, and before either was shown, came out as the text's own colour once they were shown: under the gtk3 theme and under the offscreen one alike. Set after the frame was shown, it held; so did one on a label alone. **[verified 2026-12-21, same: the label of a group of Horda's whose tab was shown, painted white on its VM's colour]**
- A label's style sheet with a `color` held, set before the frame was shown and after. **[verified 2026-12-21, same, offscreen under gtk3 for after; and before, in Horda's tests, on mutter 50.1 headless]**

## R_pyside_dbus — Can PySide6's QtDBus call the desktop's notification server?

- No: it sends a Python `int` as a signed 32-bit one, `i`, also through a `QDBusInterface` that introspected the method, and the server's `Notify` and `CloseNotification` take an unsigned one, `u`; GDBus, as GNOME Shell's server is, refuses the call: "Type of message, “(sisssasa{sv}i)”, does not match expected type “(susssasa{sv}i)”". **[verified 2026-12-20, PySide6 6.12.1, Fedora 45, against a GDBus server of the same interface]**
- `QDBusArgument << int` writes an unsigned 16-bit one, `q`, and overflows past it; PySide6 has no other way to write a number of a given width. **[verified 2026-12-20, same]**
- It receives a signal: `QDBusConnection.connect` with a slot given by `SLOT("name(QDBusMessage)")` got logind's `PrepareForSleep`; with the slot's bare name, it answers `False`. **[verified 2026-12-20, same]**
- jeepney writes a message with the signature it is given, a variant as a pair of its signature and its value, and leaves reading the socket to its caller. It has no type hints. **[src: jeepney 0.9.0, `low_level.py`, `wrappers.py`]**
- jeepney's `MatchRule.matches` compares the sender as it is written in the rule, where a signal names its sender by its unique name: a rule with a well-known name matches none. **[src: same, `bus_messages.py`]**

## R_qtjambi — Can Kotlin on the JVM stand on Qt WebEngine and qtermwidget through QtJambi, and what does that take?

What is verified comes from a prototype, two web views over two qtermwidgets in one window, run on 2026-12-25 with Kotlin 2.5.0, Java 25, QtJambi 6.12.1 and Qt 6.12.1 in a Fedora 45 container, natively on Wayland under mutter 51.2 headless, without a GPU and with Chromium's sandbox off, as it ran as root. The commit `0bf20f6` has it: `design/ideas/kotlin-app/try.sh OUT` builds and runs it there, after `tests/in-container fedora` made the image that it starts from. Not tried: the GPU, Chromium's sandbox, qtermwidget's hot spots, a Flatpak, and days of use, where the garbage collector and Qt's own deleting would have to agree.

- QtJambi is a binding of Qt for Java, not Qt's own: GitHub names a single contributor. It is under LGPL 2.1 or GPL 3. Fedora has no package of it. **[verified 2026-12-30, api.github.com, its README; 2026-12-25, Fedora 45]**
- Each release of it is for one minor version of Qt, the latest and the LTS ones. 6.11.3 is out too, the version of Qt in Flathub's BaseApp; whether it builds against that one is open. **[docs: its First-Steps-With-QtJambi.md and Versions.md, 6.12.1; verified 2026-12-30, Maven Central]**
- Its files on Maven Central don't load with Fedora 45's Qt, though both are 6.12.1: they want the symbol version `Qt_6_PRIVATE_API`, and Fedora's Qt has `Qt_6.12_PRIVATE_API`. Its docs say to build it for a distribution's Qt. **[verified 2026-12-25; docs]**
- That build took 31 minutes on 4 CPUs with most modules left out. Its CMake build, the default, doesn't find Fedora's Qt and says itself that it is unverified on Linux; the one through qmake works. The prototype's `build-qtjambi.sh` was tidied up after its build and hasn't built QtJambi from nothing since. **[verified 2026-12-25]**
- Qt WebEngine works: pages load and take real keys, and `QWebEnginePage.createWindow`, overridden in Kotlin, is called. **[verified 2026-12-25]**
- An event filter for the whole application, which crashes PySide once a web view takes the focus (`R_qt_webengine`), took a focused page and its keys without a crash. **[verified 2026-12-25]**
- qtermwidget, which QtJambi knows nothing of, works in about 80 lines without C++: Java's FFM API calls the mangled symbols that ctypes calls from Python (`R_qtermwidget`), and `QNativePointer` wraps a C++ pointer and gives it, as shiboken does. Real keys, the text read back, a font, its own signals and writing to its pty all worked. **[verified 2026-12-25]**
- An exception in a slot is logged with its stack trace, and the app runs on. **[verified 2026-12-25]**
- `connect` ends in a vararg, so Kotlin's lambda can't follow the parentheses: `connect(QMetaObject.Slot1<Boolean> { … })`. **[verified 2026-12-25]**
- The app's own process took 785 MB with the prototype's window, the same in PySide 605 MB; the window showed after 2 to 3 s, in PySide after 0.5 s, not counting Python's own start. **[verified 2026-12-25]**
- It unpacks its native files at each start, unless `io.qt.deploymentdir` names a place that keeps them, which its docs say makes the start much quicker. The times above are without it. **[docs: its Options.md, 6.12.1; src: the prototype's `drive.py`]**

## R_electron — What would an app like Horda get from Electron, and what does Electron ask of it?

Looked up on 2026-12-20, when Electron was 45.8.2, and never tried: no prototype was made. Releases and package counts will have moved on.

- A new major comes every eight weeks, and the newest three are supported, so each lasts about 24 weeks: 41 on 2026-03-10 with Chromium 146, 42 on 05-05 with 148, 43 on 06-30 with 150, 44 on 08-24 with 152, 45 on 10-21 with 156. **[docs, electronjs.org/docs/tutorial/electron-timelines; releases.electronjs.org/releases.json]**
- Chrome has had a new major every two weeks since 152: 156 on 2026-10-07, 160 on 2026-12-09. Electron 45 came two weeks after Chrome 156, and on 2026-12-20 was four majors behind Chrome. **[docs, same; chromiumdash's stable releases]**
- Each supported major gets a release every few days: 45 had seven between 2026-12-02 and 12-18, which moved its Chromium from 156.0.8078.114 to .159. Every 43 since October names 150.0.7871.250, so an older major's version doesn't show which fixes were brought back to it. Qt WebEngine's take weeks to months (`R_qt_webengine_updates`). **[docs, releases.electronjs.org/releases.json]**
- It keeps Chrome's layout of processes: the GPU's work in a process with a sandbox of its own, and the network service in another, where Qt WebEngine has both in the app's own process (`R_qt_webengine_sandbox`). **[unverified]**
- On Ubuntu, AppArmor's rule on user namespaces hits an Electron app as it hits Qt WebEngine. Ubuntu 26.04 ships profiles, unconfined with `userns`, only for the Electron apps it knows, each at its install path: `code`, `slack`, `Discord`, `obsidian`, `signal-desktop`, `element-desktop`. An app run from a checkout would need one for its `node_modules/electron/dist/electron`. **[verified 2026-12-20, `/etc/apparmor.d` of Ubuntu 26.04]**
- Fedora 45 has no package of Electron. **[verified 2026-12-30, `dnf repoquery`]** It comes from npm, whose package `electron` declares no install script: the binary comes when `install-electron` or the first run fetches it. **[unverified]**
- Packages that npm installs for each, counting itself: `electron` 13, of which only the fetched binary runs; `@xterm/xterm` 6.0.0 with `@xterm/addon-fit` and `@xterm/addon-webgl` 3, none with a dependency; `node-pty` 1.1.0 2. To build and check: `typescript` 7.1.2 22, `@biomejs/biome` 11, both native binaries, one for each platform, and `@playwright/test` 3. **[verified 2026-12-20, `npm install --dry-run`, npm 9.2.0]**
- The usual ones bring far more: `electron-builder` 277, `@electron/packager` 49, `eslint` with `typescript-eslint` 95, `vitest` 62, `mocha` 25, webpack with webpack-cli 76, and 244 with webpack-dev-server and source-map-loader. **[verified 2026-12-20, same]**
- `node-pty` is native code, and 1.1.0 has prebuilt files for macOS and Windows only: on Linux its install compiles C++ with node-gyp, which needs a compiler, make and Python. **[src, the package's `prebuilds/` and `scripts/prebuild.js`]** It stands on node-addon-api, Node's stable ABI, so one build should serve every version of Electron. **[unverified]**
- Electron 45 runs Node 24.24, which runs TypeScript by stripping its types if the syntax is erasable. **[docs, releases.electronjs.org/releases.json]** Whether Electron's main process allows that is open; a renderer can't, so its code has to be compiled, or be JavaScript with JSDoc types that `tsc` checks. **[unverified]**
- A renderer loads ES modules itself, so no bundler is needed; whether from `file://` or only from a protocol of the app's own, `protocol.handle`, is open. **[unverified]**
- The main process is Node with the user's full rights, and Chromium's sandbox doesn't guard what a renderer sends to it. Electron's checklist for a page that isn't trusted: a view with the sandbox and context isolation on and Node off, the defaults; `setWindowOpenHandler` and `will-navigate` to keep it at its address; `setPermissionRequestHandler` to refuse it the camera and the rest; `shell.openExternal` only with a checked address; the app's own pages with a Content Security Policy and nothing remote; a preload that hands over a few named calls through `contextBridge`, never `ipcRenderer` itself; and each message's sender checked. **[docs, electronjs.org/docs/latest/tutorial/security]**
- Its fuses, such as the one that turns off `ELECTRON_RUN_AS_NODE`, are set by rewriting its binary. **[docs, same]**
- Playwright drives it through Chromium's DevTools protocol, so the keys it presses are Chromium's own events, not the compositor's. **[unverified]**
- Kotlin/JS has declarations for Electron, JetBrains' `kotlin-electron`, which itself declares the npm package `electron`, and for Node, `kotlin-node`, but none for xterm.js. Its Gradle plugin downloads Node.js and Yarn unless told otherwise, and bundles a browser target, as a renderer would be, with webpack. **[docs, kotlinlang.org/docs/js-project-setup.html; src, `kotlin-electron`'s package.json on Maven Central]**
- For a Mac it has built in what Qt or Horda would have to add: `Notification`, `powerMonitor`'s resume, `app.requestSingleInstanceLock`, a hidden title bar that keeps the traffic lights, and ⌘ as `metaKey` with no swap to undo. **[docs, electronjs.org]** Its binary for arm64 is 121 MB zipped. **[verified 2026-12-20, 45.8.2]**
- That macOS build has only the linker's ad-hoc signature, with no Developer ID, seal or notarization, so Gatekeeper refuses it once it is quarantined, and an app handed out as a download has to sign it; Homebrew disabled its `electron` cask on 2026-09-01 for `fails_gatekeeper_check`. **[verified 2026-12-20, the zip's launcher and file list; src, homebrew-cask's `Casks/e/electron.rb`]** What npm fetches isn't quarantined, so from a checkout Gatekeeper shouldn't look; the Dock would then say "Electron", and setting a fuse breaks the signature until it is signed again. **[unverified]**
- `app.getAppMetrics()` says of each process whether it is sandboxed, but on macOS and Windows only. **[unverified]**

## R_gtk_keys — Where do the keys go in a window of tabs with web pages?

- `Adw.TabView` has keys of its own, all on by default, which it takes before a page in a tab sees them: Ctrl+Tab and Ctrl+Shift+Tab, Ctrl+Page Up and Down and Ctrl+Home and End, these four with Shift to move the tab, and Alt+0 to Alt+9. `shortcuts=NONE` turns them off. **[docs; verified 2026-12-14, libadwaita 1.10.0]**
- A `WebKit.WebView` has a hidden `Gtk.TextView` as its first child and passes every key on to it as well. After the page got Ctrl+Tab or Ctrl+Shift+Tab, that view emits `move-focus` on the window, and the focus goes into it or out of the page. **[verified 2026-12-14, WebKitGTK 2.54.3]**
- Tab and Shift+Tab that the page doesn't take move the focus the same way, without `move-focus`. **[verified 2026-12-14, same]**
- `grab_focus()` works on a widget that isn't shown, such as a page in a tab in the background, and then it gets the keys. **[verified 2026-12-14, GTK 4.24.2]**
- `set_selected_page()` from a page that has the focus gives it back to the widget that had it last in the page it shows, after that page's `map`: focus given there is lost, and given after `set_selected_page()` it stays. **[verified 2026-12-15, libadwaita 1.10.0]**
- A `Gtk.SearchEntry` with a key capture widget gets the letters typed anywhere in it, but the focus stays where it was, so Enter goes there. `search-started` comes with the first letter in an empty entry. **[verified 2026-12-14, same]**
- A key event's keycode is the key's place, Linux's code plus 8; its keyval follows the layout. On a French keyboard the key 1 types `&`, and `1` only with Shift. **[docs, xkeyboard-config]**
- A `Vte.Terminal` takes Tab, Shift+Tab, Ctrl+Tab and Ctrl+Shift+Tab itself, and keeps the focus. **[verified 2026-12-14, VTE 0.84.1]**
- A click on a `Gtk.MenuButton` with `focus_on_click` false leaves the focus where it was. Once its popover closes, GTK gives the focus to the button, after the popover's `closed` signal: focus given back in that signal is lost, and from an idle callback it stays. **[verified 2026-12-14, GTK 4.24.2]**
- `grab_focus()` on a row of a list in a `Gtk.ScrolledWindow` scrolls to it only if the rows have their places: not when the popover that holds the list is mapped for the first time, and not right after `invalidate_filter()`. After the next `after-paint` of the frame clock they have them. **[verified 2026-12-14, same]**
- While an autohide `Gtk.Popover` has the keyboard, its keys reach it alone: the window's controllers don't see them, also in the capture phase. **[verified 2026-12-14, GTK 4.24.2, mutter 51.2]**
- `popup()` maps a popover and gives it the focus at once only if it can be placed: while its parent waits to be laid out again, as right after another tab was shown, that comes a moment later, and the keys typed meanwhile go to the window and the widget that had the focus. **[src: GTK 4.24.2, `gtk/gtkpopover.c`, `gtk_popover_show`; verified 2026-12-14, GTK 4.24.2, mutter 51.2]**
- A popover that closes with the focus in it leaves it there until the window's next `after-paint`, and keys typed meanwhile go nowhere. Then the window gives the focus to the first widget that takes it, from the popover's parent up, unless a visible widget took it before. **[src: GTK 4.24.2, `gtk/gtkwindow.c`, `_gtk_window_unset_focus_and_default`, `gtk_window_root_set_focus`; verified 2026-12-14, same]**
- An `Adw.Dialog` leaves the focus where a widget in it put it while the dialog was mapped. **[verified 2026-12-14, libadwaita 1.10.0]**
- An `Adw.PreferencesDialog` with one page shows no tabs; with two it shows them, as an `Adw.ViewSwitcher`. **[verified 2026-12-14, same]**

## R_gtk_font_dialog — What do GTK's font dialog and its button do with the keys and the focus?

- A `Gtk.FontDialog`'s filter gets `Pango.FontFamily` items or `Pango.FontFace` ones, depending on the level asked for; `choose_font()` asks for a face and a size. **[docs]**
- Its window opens with the focus in its search. Enter there takes no font. The first Down moves the focus into the list and chooses nothing, the next arrow chooses, and Enter then takes the font. **[verified 2026-12-14, GTK 4.24.2]**
- Enter in its size field takes no font either. **[verified 2026-12-14, same]**
- Once the dialog of a `Gtk.FontDialogButton` closed, its window has no focus at all: keys go nowhere, and Escape no longer reaches an `Adw.Dialog` that holds the button. **[verified 2026-12-14, GTK 4.24.2, libadwaita 1.10.0]**

## R_vte — What does VTE, GNOME's terminal widget, give the program that it runs?

- `spawn_async` gives the program `TERM=xterm-256color`, `COLORTERM=truecolor` and `VTE_VERSION`, and the rest of the app's environment. **[verified 2026-12-14, VTE 0.84.1]**
- Unless told otherwise it keeps 512 lines to scroll back through, and its font is `monospace` at 10 points. **[verified 2026-12-14, same]**
- `reset(False, False)` turns off what a program switched on, as DECRQM (`CSI ? Pm $ p`) answers: the cursor shows again, the mouse (1000, 1006) and the cursor keys' application mode go off. **[verified 2026-12-14, same]**
- A terminal has no pty until `spawn_async` makes one, and drops the keys typed before that, focused or not: no `commit` signal, nothing reaches any program. **[verified 2026-12-15, same]**

## R_qtermwidget — What does qtermwidget, LXQt's terminal widget, take from Python, and how quickly does it draw?

- Fedora 45 packages qtermwidget 2.5.0 as `qtermwidget`, with `qtermwidget-devel`; Ubuntu 26.04 as `libqtermwidget6-2`, with `libqtermwidget6-2-dev` and `qtermwidget6-data`. Both package shiboken6's generator, neither Python bindings for qtermwidget. **[verified 2026-12-16, `dnf repoquery`, `apt-cache`]**
- `libqtermwidget6.so.2` exports QTermWidget's methods under their C++ symbols. `createTermWidget`, which its header declares `extern "C"`, it doesn't export; `QTermWidget::createWidget(int)`, a virtual, it does: `new QTermWidget(startnow)`, given as its QTermWidgetInterface part, 40 bytes into the new object on x86-64, which the part's vtable says ("offset to top"). **[verified 2026-12-16, `nm -D`, qtermwidget 2.5.0; src: `lib/qtermwidget.cpp`]**
- What sets it up is no slot, so Qt can't call it by name: `setTerminalFont`, `setColorScheme`, `setHistorySize`, `setCustomKeyBindingsDir`, which is a member, not static, `setOsc8HyperlinksEnabled`, `getPtySlaveFd`, `setShellProgram`, `setArgs`, `sendText`. `copyClipboard`, `pasteClipboard`, `setKeyBindings` and `saveHistory(QIODevice*)`, which writes the history and the screen as plain text, are slots. **[src: qtermwidget 2.5.0, `lib/qtermwidget.h`]**
- Called through ctypes, by their symbols, with `this` first, they work from PySide 6.12.1: a QFont as `shiboken6.getCppPointer` gives it, a QString laid out as `QString::fromRawData` makes one (no data of Qt's, a pointer to UTF-16, a length). Its signals connect by name: `bell(QString)`, `urlActivated(QUrl,bool)`, `titleChanged()`, and its display's `changedContentSizeSignal(int,int)`. `sendData(const char*,int)` doesn't: PySide says that parameter 0 "cannot be converted". **[verified 2026-12-16, PySide6 6.12.1, qtermwidget 2.5.0, Fedora 45]**
- Neither `startShellProgram` nor `startTerminalTeletype` called, its pty is still read and written: what goes into the pty's other side, `getPtySlaveFd`, it draws, and the keys, the mouse and its answers come out there, in raw mode as they are. `startTerminalTeletype` sends those to `sendData` instead. **[verified 2026-12-16, same; src: `lib/Session.cpp`, `runEmptyPTY`]**
- It answers DA with `CSI ? 1 ; 2 c`, DA2 with `CSI > 0 ; 115 ; 0 c`, DSR 6, and OSC 11 with the background as `rgb:…`; `CSI 21 t`, OSC 52, `CSI ? 996 n` and DECRQM for 2026 it leaves unanswered. The mouse it reports in SGR (1006) when asked, the focus with 1004. Its pty takes its size as the widget is resized, at once. **[verified 2026-12-16, same]**
- With no keytab named, its keys are those of `default.keytab` in its data folder, or, without that file, a built-in one that knows Tab alone. There Backspace sends `^H`, Ctrl+Space a space, Shift+Return `ESC O M`, F1 to F4 with modifiers `ESC O * P`, and Shift with the arrows and the page keys scroll its history off the alternate screen. `setCustomKeyBindingsDir` replaces that folder for every lookup and every QTermWidget. **[verified 2026-12-16, same; src: `lib/KeyboardTranslator.cpp`, `lib/kb-layouts/default.keytab`]**
- Of what a program prints, nothing makes it act outside its widget: it has no clipboard request (OSC 52) and no pictures; OSC 10 and 11 with a colour change its own colours, from 2.5.0 on OSC 12 too (2.4.0 not tried); OSC 31 makes its session emit `openUrlRequest`, which nothing connects. It starts a process only for `startShellProgram`; its ZModem is commented out. **[src: qtermwidget 2.3.0 and 2.5.0, `lib/Vt102Emulation.cpp` `processWindowAttributeChange`, `lib/Session.cpp` `setUserTitle`; `grep` for `openUrl`, `QDesktopServices`, `QProcess`]**
- But `CSI 8 ; lines ; columns t` makes its screen that size, each number up to 40959, as a number stops growing once past `MAX_ARGUMENT`, 4096; then its session sets it back to the size of its widget. In the while between, `CSI 8 ; 5000 ; 5000 t` took 820 MB more, `CSI 8 ; 10000 ; 10000 t` 1.5 GB, `CSI 8 ; 20000 ; 20000 t` more than 4 GB. **[src: 2.3.0, 2.4.0 and 2.5.0, `lib/Vt102Emulation.cpp` `processToken`, `addDigit`, `lib/Session.cpp` `updateTerminalSize`; verified 2026-12-16, VmHWM, qtermwidget 2.5.0, Fedora 45 container]**
- Its tokenizer keeps a control sequence going over C0 controls, which it carries out where they are, all but CAN, SUB and ESC, which end the sequence; over DEL, which it skips; over `:`, which it takes as `;`, and `$`; from 2.4.0 on, over `<`, `=`, `>` and `?` after the first parameter byte. Any other byte that is no parameter's ends the sequence, a character past ASCII too. U+009B starts one as `ESC [` does. It decodes UTF-8 alone: `ESC % @` changes nothing. **[src: 2.3.0, 2.4.0 and 2.5.0, `lib/Vt102Emulation.cpp` `receiveChar`, `lib/Emulation.cpp` `receiveData`]**
- No final byte `}` means anything to it, in any kind of control sequence, and `}` is in no class of its tokenizer's. CAN and SUB, on their own, print `▒`. **[src: 2.3.0, 2.4.0 and 2.5.0, `lib/Vt102Emulation.cpp` `processToken`, `initTokenizer`]**
- The mouse goes to the program after `CSI ? 1000 h`, 1002 or 1003, and no longer after `CSI ? … l` of any of 1000 to 1003; it ignores `CSI ? 1001 h`. Bracketed paste is `CSI ? 2004 h` and `l`. 1000, 1002, 1003 and 2004 are saved with `CSI ? … s` and restored with `r`; RIS turns them all off, also as saved, DECSTR none. **[src: 2.3.0, 2.4.0 and 2.5.0, `lib/Vt102Emulation.cpp` `setMode`, `resetMode`, `restoreMode`, `resetModes`]**
- Neither its `TerminalDisplay` nor its `Session` exports a symbol. Its `Emulation` exports `programUsesMouse` and `programBracketedPasteMode`, but it has no parent, and no exported method leads to it from a QTermWidget. **[verified 2026-12-16, `nm -D`, qtermwidget 2.5.0; src: `lib/Session.cpp`]**
- Its paste, Ctrl+Shift+V's `pasteClipboard` and a middle click's, puts the text between bracketed paste's marks as it is in 2.3.0 and 2.4.0, so that `ESC [ 201 ~` in it ends the paste early; 2.5.0 writes that ESC as the text `\033`. A middle click pastes the selection unless the mouse goes to the program and Shift isn't held. What is dropped on it it types without the marks, the names of dropped files quoted. **[src: `lib/TerminalDisplay.cpp` `bracketText`, `emitSelection`, `mousePressEvent`, `dropEvent`, 2.3.0, 2.4.0 and 2.5.0]**
- `sendText` makes a key event of the text, which it encodes to UTF-8 and writes to the pty before it returns; it keeps no copy of the text. **[src: 2.3.0 and 2.5.0, `lib/Vt102Emulation.cpp` `sendText`, `sendKeyEvent`]**
- A press of the left button on an address it found emits `urlActivated` with any modifiers or none, the press going to a program that takes the mouse as well; it opens nothing itself. Links that programs set (OSC 8) are on until turned off. **[src: `lib/TerminalDisplay.cpp`, `mousePressEvent`; `lib/Filter.cpp`, `UrlFilter::HotSpot::activate`; `lib/Filter.h`, `HyperlinkFilter`]**
- A link that a program sets is a hot spot of its own class, `HyperlinkFilter::HotSpot`, an address found in the text a `UrlFilter::HotSpot`. Where both are, the link wins: a click hands on its address, not the one that its text shows, and `urlActivated` says nothing of which it was. Turned off, the text of such a link is an address's hot spot again. **[verified 2026-12-17, qtermwidget 2.5.0, Fedora 45, offscreen; src: 2.5.0, `lib/qtermwidget.cpp` `QTermWidget::init`, `lib/Filter.cpp` `HyperlinkFilter::HotSpot::activate`]**
- `getHotSpotAt(int, int) const`, exported, gives the hot spot at a line and column of the screen. Its class is in the type info that its vtable points at, a pointer before where the object's vtable pointer points; the type infos of both classes are exported, `_ZTIN7Konsole15HyperlinkFilter7HotSpotE` and `_ZTIN7Konsole9UrlFilter7HotSpotE`, so ctypes compares the addresses. **[verified 2026-12-17, same, `nm -D`]**
- A hot spot reaches a column past its text: a click on the space after a link or an address activates it. A press on a link activates it as one on an address does, with no key held, and the program that takes the mouse gets the press and the release all the same. The link under the pointer is underlined, with no key held. **[verified 2026-12-17, same]**
- A link's hot spot says its line and its columns as cells, its `endColumn` the one after its last; it has one only where it stays on one line: a link wrapped onto the next line had none. **[verified 2026-12-17, same]**
- `saveHistory`, with no history kept, writes the screen's lines and one more below them, each only as far as anything was drawn on it, so that spaces never drawn are left out. Each ends with a line feed, but a line that wrapped, which runs on into the next, and the last, which has one only where it doesn't fill its line: with the line below the screen empty, the text has lines + 2 pieces between line feeds, one fewer for each line that wrapped; after an erase, that line may be spaces to its end. A wide character is written once, for its two cells; a combining mark after the character it joins. **[verified 2026-12-17, same, and in a terminal tab through tmux 3.8]**
- It measures a character's cells with glibc's `wcwidth`, which it imports, not with utf8proc, a build option of its. **[verified 2026-12-17, `nm -D`, qtermwidget 2.5.0, Fedora 45]**
- Built with utf8proc, as Ubuntu 26.04's 2.3.0 is, it measures them with `utf8proc_charwidth`, and a private-use character, which that gives no width, as one cell. **[src: 2.3.0 and 2.5.0, `lib/konsole_wcwidth.cpp`; verified 2026-12-20, the symbols in Ubuntu's library]**
- Its display sets a pointer of its own only as the program takes the mouse or lets it go, in `setUsesMouse`: an arrow, or an I-beam; never a hand. An address it found is underlined while the pointer is over it, with any modifiers or none. **[src: 2.5.0, `lib/TerminalDisplay.cpp` `setUsesMouse`, `mouseMoveEvent`, `paintFilters`]**
- It draws that line itself, at the cell's bottom less the descent, plus the underline position, of its display's font: by the metrics of the first family listed, whichever font the letters come from. What a program underlines, SGR 4, Qt draws with the letters' font. **[src: 2.5.0, `lib/TerminalDisplay.cpp` `paintFilters`; verified 2026-12-30, qtermwidget 2.5.0, Fedora 45, offscreen]**
- `getHotSpotAt(const QPoint&)`, a member that 2.3.0 has too, takes a point of the display and gives the place that its filters marked there, as a press there finds it, or null. Only `UrlFilter` and, from 2.5.0, `HyperlinkFilter` mark places, both as links, and the latter none after `setOsc8HyperlinksEnabled(false)`. A press on selected text starts a drag instead, and hands on no link. **[src: 2.3.0 and 2.5.0, `lib/qtermwidget.cpp` `getHotSpotAt`, `init`; 2.5.0, `lib/Filter.cpp` `HyperlinkFilter::process`, `lib/TerminalDisplay.cpp` `mousePressEvent`; verified 2026-12-17, Horda's tests, qtermwidget 2.5.0, Fedora 45 container]**
- A press of the left button selects, rather than going to a program that takes the mouse, only with Shift held, whatever else is. With Ctrl and Alt as well, it selects a rectangle; with Ctrl and no Alt, its copy leaves the line breaks out, so that the lines run together as one. No setting changes which keys do which. A drag that starts on what is selected ends with nothing selected. **[src: 2.5.0, `lib/TerminalDisplay.cpp` `mousePressEvent`, `_columnSelectionMode`, `_preserveLineBreaks`; verified 2026-12-21, qtermwidget 2.3.0, offscreen, and Horda's tests, 2.3.0 on Ubuntu 26.04 and 2.5.0 in a Fedora 45 container]**
- `getSelectionStart(int&, int&)` and `getSelectionEnd`, exported by 2.3.0 too, give the first cell selected and the last, line and then column: of a rectangle, its top left corner and its bottom right one, whichever way it was dragged, both inside it. With nothing selected, both give the cursor's cell. **[verified 2026-12-21, same]**
- Its copy of a rectangle takes the same columns of every line, and keeps the spaces drawn at their ends: the decoder that `Screen::selectedText` makes keeps them, as it does by default. It ends no line that wrapped, so that such a line runs on into the next, and leaves out the cell of a wide character's right half. **[src: 2.5.0, `lib/Screen.cpp` `selectedText`, `writeToStream`, `copyLineToStream`; `lib/TerminalCharacterDecoder.cpp` `PlainTextDecoder`, `decodeLine`]**
- It hints its font fully, whatever the font asks for, and rounds a cell's width to whole pixels. It draws a run of text at the font's own advances, not cell by cell: with Noto Sans Mono, Fedora's `Monospace`, at 10 points, the cell is 8 pixels, a glyph 8 in regular and 9 in bold, so that 80 bold characters end 80 pixels too far; at 11 points, the regular ones 80 too early. Block characters it draws as glyphs, with a line beside each where the cell was rounded up, as at 10 and 12 points with each of 5 fonts; `setDrawLineChars` is for frames alone. Its display draws with the QFont that `QWidget.setFont` gives it, and keeps its cells. Hinted in height alone and spaced to its cell, a font ended within 3 pixels of its cells after 81 characters, with 5 fonts at 7 sizes, at scales of 100 % to 200 %. **[verified 2026-12-25, qtermwidget 2.5.0, Fedora 45, offscreen]**
- A cell of whole pixels is none on a display scaled to 125 %: 9 are 11.25 of the display's. There, a text font stretched to its cells and half a pixel more left lines of 4 to 10 in 255 between columns, which the owner saw on the laptop, and DejaVu Sans Mono of 73 between rows. Glyphs that fill the cell and go 0.75 of the display's pixels past each edge left none, or 1 in 255, at 100 % to 200 %, with greyscale text and with smoothed subpixels, in 2.5.0 and 2.3.0. **[verified 2026-12-25, mutter 51.2 headless at 125 %, and offscreen; Fedora 45, Ubuntu 26.04 container]**
- Qt takes a character from the first of a QFont's families that has it, also from a TrueType font given to `addApplicationFontFromData`, with no file; the weight of the letters, which come from the second family, it takes from the face it finds in the first: with no bold face there, bold text is regular. The line's ascent is the first's. **[verified 2026-12-25, PySide6 of Fedora 45 and of Ubuntu 26.04]**
- `OSC 12 ; #rrggbb` colours its cursor in 2.5.0, across a new colour scheme and RIS; `OSC 12 ;` with no colour gives the cursor the text's again, and `OSC 112` does nothing. 2.3.0 ignores OSC 12. Neither takes a colour for the selection: it swaps the cell's own two, whatever OSC 17 and 19 say (2.5.0), and no exported method sets one. **[verified 2026-12-25, offscreen, 2.5.0 on Fedora 45, 2.3.0 in an Ubuntu 26.04 container; `nm -D`, 2.5.0]**
- Every wheel event becomes one click for a program that takes the mouse, however small its angle, as a touchpad's are; without one, an Up or Down key for every 5 degrees. A bell it hands to `bell` alone, with no beep: QTermWidget sets `NotifyBell`. `setColorScheme` takes a Konsole `.colorscheme` file and keeps the scheme by the file's name; a colour is `r,g,b` or `#rrggbb`. **[src: `lib/TerminalDisplay.cpp` `wheelEvent`; `lib/qtermwidget.cpp`; `lib/ColorScheme.cpp`]**
- A bell that comes less than 500 ms after the last one it told of, it swallows: `bell` says nothing of it, then or later. **[src: 2.5.0, `lib/TerminalDisplay.cpp` `bell`, `_allowBell`; verified 2026-12-25, Horda's tests, 2.5.0, Fedora 45]**
- An address it finds is any scheme's, `[A-Za-z0-9_-]+://` and then ASCII alone, without `"` and `<`, or an email address. From its end it leaves out `.`, `?`, `!`, `:`, `;`, `,`, `'` and every bracket, round or square, so that `https://en.wikipedia.org/wiki/Cod_(fish)` loses its last one. **[src: 2.5.0, `lib/Filter.cpp` `FullUrlRegExp`, `EmailAddressRegExp`]**
- lazygit's diff in tmux, 177 by 55, scrolled with 150 clicks of the wheel a second, as tmux reads them, for 4 s: a terminal of Horda's own, pyte's screen painted in Python (`D_qtermwidget`), took 97 % of a core and fell behind, the 4 s took 5.3; qtermwidget 13 %, Horda's Python passing every byte on included, and kept up. At 60 clicks a second, 62 % and 22 %. tmux sent 3.1 MB to either. **[verified 2026-12-16, offscreen, AMD Ryzen AI 9 HX 370, Fedora 45 container, qtermwidget 2.5.0, pyte 0.8.2, tmux 3.8, lazygit 0.67.0]**
- With a history, `setSelectionStart(line, 0)`, `setSelectionEnd(line, columns - 1)` and `selectedText(true)` give what one line shows, counted from the history's first: exactly, however the lines wrapped, and also after the widget became narrower. They change the screen's selection and tell nobody, so nothing is drawn if it is put back before the event loop goes on; `setSelectionStart(0, -1)` leaves nothing selected. A screen of 27 lines took 0.15 ms. But they select rectangles alone, so a selection of running text that they replaced can't be put back. **[verified 2026-12-26, 2.5.0 on Fedora 45 with a real hc, and 2.3.0 in an Ubuntu 26.04 container; src: both, `lib/qtermwidget.cpp`, `lib/Screen.cpp` `setSelectionStart`]**
- Its display has one QScrollBar, hidden, whose value is the history's line at the top of what it shows, and which scrolls it as it is set. Scrolled back, it stays there while the program prints, also with the history full, and a key typed goes back to the end. On the alternate screen, there is no history, and it is there again after. **[verified 2026-12-26, both, same]**
- `CSI 2 J` puts the screen, blank lines too, into the history first; `CSI H CSI J` doesn't; `CSI 3 J` empties the history. So each attach of `hc`'s left a screen of blank lines above the history and another below it, and with CSI J in place of the paint's two CSI 2 J, one line each. `ESC \` in place of CAN ends an unfinished sequence as well, without the `▒`, but an unfinished title is taken as it is. **[verified 2026-12-26, 2.5.0 with a real hc, the CAN also in 2.3.0; src: 2.5.0, `lib/Screen.cpp` `clearEntireScreen`]**

## R_alacritty — How does Alacritty find a web address on its screen, and open it?

- By a regular expression over the text that the screen shows, its default hint: a scheme of `ipfs:`, `ipns:`, `magnet:`, `mailto:`, `gemini://`, `gopher://`, `https://`, `http://`, `news:`, `file:`, `git://`, `ssh:` or `ftp://`, then anything but controls, spaces, `<>"`, `{|}`, `^`, a backtick and a backslash. `xdg-open` opens it, with the address as its last argument. **[src: Alacritty master, 2026-12-16, `alacritty/src/config/ui_config.rs` `URL_REGEX` and `Hints::default`, `extra/man/alacritty.5.scd`]**
- Its post-processing cuts an address at a `)` or `]` that no bracket before it in the address opened, and then drops `.`, `,`, `:`, `;`, `?`, `!`, `(`, `[` and `'` from its end, one after another; links that a program sets (OSC 8) it leaves as they are. **[src: same, `alacritty/src/display/hint.rs`, `hint_post_processing`]**
- The address under the pointer is underlined and the pointer is a hand; while the program in the terminal takes the mouse, only with Shift held. It opens when the left button is let go; the press starts a selection as any other. Ctrl+Shift+O labels every address on the screen, for the keyboard. **[src: same, `display/hint.rs` `highlighted_at`, `display/mod.rs` `update_highlighted_hints`, `input/mod.rs` `on_mouse_release`]**
- Its search follows lines that wrapped, also beyond what the screen shows. **[src: same, `display/hint.rs` `visible_regex_match_iter`, `MAX_SEARCH_LINES`]**
- Its pointer is a hand over the address underlined; else an arrow while the program takes the mouse and Shift isn't held; else an I-beam. It is worked out again as the pointer moves and as a modifier changes. **[src: Alacritty master, 2026-12-17, `alacritty/src/input/mod.rs` `cursor_state`, `modifiers_input`, `mouse_moved`]**

## R_pty — How does a program get a pty of its own as its terminal?

- A session leader that opens a tty without `O_NOCTTY`, and has no controlling terminal yet, gets it as its controlling terminal. **[docs: credentials(7), open(2)]**
- `posix_spawn` carries out the attributes, `POSIX_SPAWN_SETSID` among them, before the file actions. **[docs: posix_spawn(3), which lists the session among neither]** A pty's other side that a file action opens by its name is then the program's terminal: it gets SIGWINCH when the pty's size changes, and `ps -o tty=` names it. **[verified 2026-12-16, glibc on Fedora 45, `tests/python/test_terminal.py`]**
- Python ignores SIGPIPE and SIGXFSZ, and a program that it starts inherits that unless they are set back to their defaults, as subprocess's `restore_signals` does. **[docs: Python's `subprocess`]**
- A `QSocketNotifier` that reads the pty fires also once every program in it ended, and reading then fails with `EIO`; under GLib's loop and under Qt's own, `QT_NO_GLIB=1`. **[verified 2026-12-20, Qt 6.10.2, Linux 7.0]**
- A pidfd, `os.pidfd_open`, turns readable once the program ended, and a `QSocketNotifier` on it fires, before the pty's hang-up or after it; `waitpid` then reaps the program at once. **[verified 2026-12-20, same]**
- A pty that is canonical, with `ECHO` off, keeps a line typed into it before any program reads; a program that switches it to raw mode then reads the line, Enter as `\n`, and also half a line. **[verified 2026-12-15, Linux 7.0]**

## R_shell_folder — How can a program find out where a shell in another terminal is?

- fish 4 reports its folder at every prompt (OSC 7, `file://<host><path>`), also without `VTE_VERSION`, so also over ssh. **[verified 2026-12-14, fish 4.2.1]**
- bash reports it only through VTE's `/etc/profile.d/vte-2.91.sh`, from a desktop package (`libvte-2.91-common` in Ubuntu), which does nothing unless `VTE_VERSION` is at least 3405. **[verified 2026-12-14, VTE 0.84.0]**
- ssh passes a variable on only if `SendEnv` names it and the server's `AcceptEnv` takes it. **[docs, ssh_config(5), sshd_config(5)]**
- `/proc/<pid>/environ` is the environment a process was started with, which what it starts inherits; `/proc/<pid>/cwd` is a link to the folder it is in, and `cd -P` there goes to that folder. **[docs, proc(5); verified 2026-12-14, Linux 7.0]**
- `pgrep` can't match the environment. `ps -p` takes several processes in one argument, apart by commas or spaces but not newlines, and `--sort=start_time` lists the oldest first. **[verified 2026-12-14, procps-ng 4.0.4]**
- Among 111 processes, one `grep -l` over every `/proc/*/environ` takes 5 ms, a `grep` for each process 100 ms. **[verified 2026-12-14, GNU grep]**

## R_terminal_keys — Which Alt keys do bash, fish, Claude Code and nano take?

- bash takes Alt with B, C, D, F, G, L, N, P, R, T, U, X or Y, Alt+0 to Alt+9 as a count for the next command, and Alt+Left and Alt+Right, a word back and on. Shift changes nothing: Shift+Alt+B is Alt+B. It leaves Alt with A, E, H, I, J, K, M, O, Q, S, V, W and Z. **[verified 2026-12-14, bash 5.3.9, `bind -p` with Ubuntu's `/etc/inputrc`]**
- fish takes Alt with B, C, D, E, F, H, L, O, P, S, T, U, V, W or Y, with the arrows, and with `.`, `/`, `<`, `>`, `#`, Enter, Backspace and Delete. Alt+P adds a pager to the end of the command line; Alt+Left and Alt+Right on an empty line go back and on through the folders it was in. It leaves Alt with A, G, I, J, K, M, N, Q, R, X, Z and the digits. **[verified 2026-12-14, fish 4.2.1, `fish --no-config -i -c bind`]**
- Claude Code takes Alt+P for the model picker, Alt+T for extended thinking and Alt+O for fast mode; Alt+B, Alt+F, Alt+D and Alt+Y edit its prompt, and Alt+Up and Alt+Down move through its diff panel and its agents view. It takes no Alt with a digit and no Ctrl+Alt. A user's `~/.claude/keybindings.json` can move each of them. **[docs, code.claude.com/docs/en/keybindings and /interactive-mode, 2026-12-14]**
- None of the three takes Alt+Page Up, Alt+Page Down, Alt+Home or Alt+End, with Shift or without. **[verified 2026-12-14, bash 5.3.9 and fish 4.2.1, as above; docs for Claude Code, as above]**
- nano takes Alt with nearly every letter, and Alt+0, Alt+Home, Alt+Page Up and Alt+Page Down: Alt+W finds the next match, Alt+C shows where the cursor is. Its help says each can be typed as Esc and then the key as well. **[verified 2026-12-14, nano 8.7.1, its help screen]**
- bash takes Esc and then T, 300 ms later, as Alt+T. fish doesn't: it takes that Esc as Esc alone. **[verified 2026-12-14, bash 5.3.9, fish 4.2.1]**
- fzf's shell keys, once sourced, take Alt+C: it changes into a folder that fzf picks. **[src, fzf 0.75.0, shell/key-bindings.bash]**
- tmux without a config takes Ctrl+B as its prefix and, outside it, only the mouse wheel on the status line. **[verified 2026-12-14, tmux 3.6]**

## R_terminal_titles — Which titles do bash, fish and Claude Code set?

- fish, in tmux, sets the folder, shortened, as its prompt shows it, `~/w/m/horda`, and the command before it while one runs, `sleep 3 ~/w/m/horda`. **[verified 2026-12-16, fish 4.2.1, tmux 3.6]**
- bash with Ubuntu's `.bashrc` sets none in tmux: the `.bashrc` puts the title into the prompt only where `TERM` is `xterm*` or `rxvt*`, and tmux's is `tmux-256color`. **[src, Ubuntu 26.04's `/etc/skel/.bashrc`; verified 2026-12-16, tmux 3.6]**
- Claude Code sets `✳ Claude Code` once it runs in a folder that the user trusts, and none while it asks whether to trust one. **[verified 2026-12-16, Claude Code 2.1.348, in tmux 3.6]**
- In a terminal that answers OSC 7501 (`R_program_status`), Claude Code's titles have no glyph: `Claude Code`, then one it makes from the conversation, such as `Single word reply`. **[verified 2026-12-17, Claude Code 2.1.351, in a pty that answers the probe]**

## R_claude_code_bell — When does Claude Code ring a terminal's bell?

- When it waits for the user, Claude Code tells by its setting `preferredNotifChannel`. `auto`, the default, sends a desktop notification in iTerm2, Ghostty and Kitty, rings the bell in macOS's Terminal.app only while that one's own bell is off, and does nothing in any other terminal, tmux among them. `terminal_bell` rings the bell, BEL, in any terminal. The setting is in `/config`, as "Local notifications", or in `~/.claude/settings.json`. **[docs, code.claude.com/docs/en/settings and /terminal-config, 2026-12-16]**
- Its `Notification` hook runs about 6 s after a permission prompt shows, unless a key is typed, and about 60 s after a turn ends with nothing typed. Whether the bell rings at the same moments, the docs don't say. **[docs, code.claude.com/docs/en/hooks, 2026-12-16]**
- It sets the terminal's title to one it makes from the conversation, after a glyph for its state; `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` stops it. **[docs, code.claude.com/docs/en/settings, /env-vars and /terminal-config, 2026-12-16]**

## R_claude_code_links — How does Claude Code show a link?

- A markdown link in a reply, `[PR #11](https://github.com/…/pull/11)`, it prints as its text alone, `PR #11`, in blue, SGR 34, with the address behind it as OSC 8 with an `id`, ended by BEL; it underlines nothing. `PR #11` written plainly is plain text. **[verified 2026-12-17, Claude Code 2.1.351, in tmux 3.8, its bytes as `pipe-pane` wrote them]**
- It sends OSC 8 in tmux, whatever tmux passes on, also for the link of its dialog that asks whether to trust a folder. **[verified 2026-12-17, same]**

## R_skills_folders — Where do coding agents look for the user's own skills?

- Claude Code: `~/.claude/skills`. **[seen on the owner's computer, 2026-12-31]**
- Codex: `$HOME/.agents/skills`, and its docs name no other for the user. **[docs, learn.chatgpt.com/docs/build-skills, 2026-12-31]**
- OpenCode: `~/.config/opencode/skills`, and `~/.claude/skills` and `~/.agents/skills` as well. **[docs, opencode.ai/docs/skills, 2026-12-31]**
- Gemini CLI: `~/.gemini/skills` or `~/.agents/skills`. **[docs, geminicli.com/docs/cli/skills, 2026-12-31]**
- Copilot CLI: `~/.copilot/skills` or `~/.agents/skills`. **[docs, docs.github.com, "Adding agent skills for GitHub Copilot CLI", 2026-12-31]**
- Cursor: `~/.agents/skills` and `~/.cursor/skills`. **[docs, cursor.com/docs/skills, 2026-12-31]**

## R_program_status — How does a program tell its terminal that it works, waits or is done, and what passes that on?

- OSC 7501, the Program Status Protocol: `ESC ] 7501 ; state=…:app=…:kind=…:msg=… ST`. The states are `idle`, `working`, `done`, `blocked` and `error`, and `clear` takes the status away. `kind`, with `blocked` alone, is `permission`, `question` or `auth`; `app` names the program in `[A-Za-z0-9_.+-]{1,32}`; `msg` is one line of UTF-8 in base64. A report replaces the one before it whole. **[docs, superlogical.com/rex/docs/build/program-status, revision 0.4 of 2026-10-10, read 2026-12-17]**
- A program asks with `OSC 7501 ; ?` and then `CSI c`. A terminal that knows the protocol answers `OSC 7501 ; ?`; every terminal answers `CSI c`, so a program that gets that answer first takes the protocol as unknown. **[docs, same]**
- `working` and `blocked` end when the program does or at the shell's next prompt (OSC 133 A); `done` and `error` stay until the terminal decides the user has seen them. Nothing is sent again to keep a status alive. **[docs, same]**
- What a report says is the program's: the terminal refuses one whose text holds a control character, shows no text as markup, sends nothing back but the answer to the probe, and says which terminal a status came from. **[docs, same]**
- Claude Code has sent it since 2.1.295. **[docs, Claude Code's CHANGELOG.md, 2026-12-17]**
- Claude Code asks once, at its start, and sends nothing more when the answer doesn't come. Answered, it sends `blocked` with `kind=permission` and the message `trust this folder` while it asks whether to trust the folder; then `clear`; `idle` at its prompt; `working` once a prompt is sent; `done` when the turn ends. Every report but `clear` carries `app=claude-code`. **[verified 2026-12-17, Claude Code 2.1.351, in a pty that answers the probe]**
- Claude Code's `working` had a message, the step that it was at: the description of the Bash command that ran. Its title was what the session is about. Its `done` had no message. **[verified 2026-12-28, Claude Code 2.1.358, in herdr-core's `terminal.list`, one session of each]**
- OpenCode asks as well, and once answered sends `idle` with `app=opencode` at its prompt. **[verified 2026-12-17, OpenCode 2.5.1, same]**
- Codex 0.163.0 and oh-my-pi send without asking; pi, Grok and Kimi Code ask first. **[docs, Orca's `src/main/agent-hooks/README.md`, its table of 2026-11-17]**
- tmux 3.6 answers only `CSI c`, so Claude Code in tmux reports nothing, and Claude Code's title keeps its glyph. A report that a program sends unasked doesn't reach the terminal outside tmux, whatever `allow-passthrough` says; wrapped in tmux's passthrough, `ESC P tmux; … ESC \` with each ESC inside doubled, it does, but only with `allow-passthrough on`. **[verified 2026-12-17, tmux 3.6, Claude Code 2.1.351]**
- tmux's master, for 3.9, answers the probe and keeps each pane's last report that names no `id` as the formats `pane_program_state`, `pane_program_name`, `pane_program_kind` and `pane_program_message`, the message decoded. It asks the terminal of each client with the same probe, among the questions it asks as it attaches, before `CSI c`, which ends them; where the answer comes, it sends that terminal the status of the active pane, and again at each change. It sends `state=clear` to a client that detaches. 3.8a, of 2026-12-09, is the latest release. **[src, tmux's `input.c`, `tty.c`, `tty-keys.c`, `server-client.c`, `tmux.1` and `CHANGES` on master, 2026-12-17]**
- tmux's master answers a pane's probe before `CSI c`. A terminal attached to it that answers its probe gets at once the status that the pane's program reported before the terminal attached, `blocked` with its kind and message, and then each change, `working` and `done`. **[verified 2026-12-17, tmux next-3.9 at 3c61c81, in a Fedora 45 container, with a terminal of Horda's own then]**
- tmux 3.7b, 3.8 and 3.8a have none of it. **[src, `input.c` at their tags]** Ubuntu 26.04 has 3.6a, the series after it 3.7b, the one after that 3.8; Fedora 45 has 3.8. **[docs, Launchpad's published sources of tmux, 2026-12-17; verified, `rpm -q tmux` in Fedora 45, tmux-3.8-2.fc45]**
- Ghostty, SwiftTerm, cmux, Rex and Herdr read it. **[docs, the comments in tmux issue 5713, 2026-10]**

## R_tmux — What does tmux do with its sessions, its clients and their terminals?

- `attach-session` ends with 0 when the session ends, as its shell exits or `kill-session` or `kill-server` ends it, and also when the client is detached, from inside or by `detach-client`. It says which on its way out: `[exited]`, `[server exited]`, `[detached (from session x)]`. **[verified 2026-12-14, tmux 3.6 and 3.8]**
- It ends with 1 if there is no such session, `can't find session: x`, or no server, `no sessions`. **[verified 2026-12-14, tmux 3.6]**
- A client that gets SIGHUP ends with 1, and its session goes on. **[verified 2026-12-14, same]**
- That a session's end ends its clients is the session option `detach-on-destroy`, `on` by default. With `off`, which a user's config may set globally, the clients go on to another session and don't end. The ending session's own value decides, so a `set detach-on-destroy on` for that session wins over the global one. **[docs, tmux(1); verified 2026-12-14, tmux 3.6 and 3.8]**
- The server, not the client, writes to a client's terminal: when the client is killed, the server still switches the terminal back to its normal screen. Only a killed server, or a terminal that is gone, leaves it on tmux's own screen. **[verified 2026-12-14, tmux 3.8, VTE 0.84.1]**
- When the server starts, it takes the environment of the client that started it as its global environment, which every session's panes get. `new-session -e NAME=value` puts a variable into that session's environment alone. **[docs, tmux(1); verified 2026-12-14, tmux 3.6 and 3.8]**
- A session's id is `$` and a number, which the server gives out; as a target, `$3` names the session by its id, and `=name` by exactly that name, where `name` alone may match the start of another one. **[docs, tmux(1); verified 2026-12-14, tmux 3.6]**
- `set-option` and `display-message` take a pane as their target: `-t =name` fails with `no such session: =name`, and `-t =name:` names the session's current pane. **[verified 2026-12-14, tmux 3.6]**
- A user option, `@` and a name, set with `set-option -t =name:` and neither `-w` nor `-p`, is the session's: `show-options -w` doesn't know it, and `list-sessions -F "#{@name}"` reads it, empty for a session that has none. **[verified 2026-12-17, tmux 3.8]**
- Key bindings are the server's: every session sees the same key tables. Which table a session's keys are looked up in is its own option `key-table`, `root` by default; `prefix` and `prefix2` are its own options too, and `None` turns them off. A key that the table lacks goes to the program in the pane, and so does a mouse event that the program asked for. **[docs, tmux(1); verified 2026-12-14, tmux 3.6, and 2026-12-15, tmux 3.8]**
- In copy mode, a key that the mode's own table lacks is looked up in the session's key table. **[verified 2026-12-15, tmux 3.6 and 3.8]**
- Without a config, the right button over a pane opens a menu that splits the pane, kills it or starts its program again; 3.8 also opens a new pane on Ctrl and a drag, and moves the pane on Alt and a drag. **[verified 2026-12-14, tmux 3.6, and 2026-12-15, tmux 3.8, `list-keys -T root`]**
- `source-file -` reads the commands from its standard input. **[verified 2026-12-14, tmux 3.6, and 2026-12-15, tmux 3.8]**
- A session has one current window for all the clients attached to it: `select-window` changes it for every one of them. **[verified 2026-12-14, tmux 3.6]**
- When a session's current window ends, its clients stay attached and show another of its windows. **[verified 2026-12-14, same]**
- The sessions of a group, made by `new-session -t`, share their windows, and each has a current window of its own. **[docs, tmux(1)]**
- An empty `default-command`, the default, starts `default-shell` as a login shell. **[docs, tmux(1)]**
- `new-session` with a command of one word runs it by `default-shell -c`, which may stay as the pane's process with the command under it, as fish 4.2.1 did; with several words, tmux runs them as they are, by the PATH, with no shell. **[verified 2026-12-15, tmux 3.6]**
- `remain-on-exit failed` keeps a pane whose program ended with a status other than 0, showing what it printed and `Pane is dead (status 1, <time>)`; a program that ends with 0 still ends the pane, and with it the session. Given in `new-session`'s own list of commands, it holds also for a program that fails at once. **[verified 2026-12-15, tmux 3.6]**
- tmux writes that line after a line feed on the pane's last row, which scrolls the pane up by one: the first line that the program printed leaves the screen, into the history. **[verified 2026-12-15, tmux 3.6]**
- Without a config, `mouse` is off in Ubuntu 26.04's tmux 3.6 and on in Fedora 45's 3.8; `history-limit` is 2000 lines. **[verified 2026-12-14, tmux 3.6 and 3.8]**
- A pane's title is the host name, as `#{host}` names it, until a program in the pane sets one with OSC 0 or OSC 2, or `select-pane -T` does. **[verified 2026-12-16, tmux 3.6]**
- With the session option `set-titles` on, off by default, tmux writes `set-titles-string`, expanded, to the terminals of the session's clients as `OSC 0 ; … BEL`: as they attach, and at every change, also with `status` off. 20 titles 30 ms apart came as 20. A title loses its control characters, and an ESC in it ends it. **[docs, tmux(1); verified 2026-12-16, tmux 3.6 and 3.8]**
- A bell that a pane's program rings, BEL, tmux rings in the terminal of each client attached to the session, by default: while the window option `monitor-bell` is `on`, and the session options `bell-action` and `visual-bell` are `any` and `off`. Any one of `monitor-bell off`, `bell-action none` or `visual-bell on` keeps it from them. **[verified 2026-12-16, tmux 3.6 and 3.8]**
- A bell rung while no client is attached sets the window's `window_bell_flag`, and rings no client that attaches later; the attach clears the flag. **[verified 2026-12-16, tmux 3.6 and 3.8]** Only the current window's: another window's flag stays through an attach. **[verified 2026-12-18, tmux 3.8]**
- A client whose terminal nobody reads any more counts as attached until its process ends: a bell rung meanwhile in the current window sets no flag, then or later. **[verified 2026-12-18, tmux 3.8, a client stopped with SIGSTOP and then killed]** After a suspend of the computer it came from, that is until the VM's sshd gives the connection up; how long that takes: **[unverified]**
- A link that a pane's program sets, OSC 8, tmux passes on only to a client whose terminal has the feature `hyperlinks`, which an `xterm-256color` terminal hasn't by default. `tmux -T hyperlinks attach-session` gives it to that client alone, and the server's `terminal-features` stay as they are. **[docs, tmux(1); verified 2026-12-17, tmux 3.8, a client in qtermwidget 2.5.0; tmux 3.6, a client in a terminal of Horda's own then]**
- `-T` is from tmux 3.2: 3.1c refuses it, `unknown option -- T`, and `tmux -T hyperlinks -V` ends with 1 there, with 0 from 3.2 on. 3.2a and 3.3a attach with `-T hyperlinks` all the same. **[verified 2026-12-17, tmux 3.1c of Debian 11, 3.2a of Ubuntu 22.04, 3.3a of Debian 12, in podman]**
- A desktop notification that a pane's program sends, `OSC 9`, reaches no client. **[verified 2026-12-16, tmux 3.6 and 3.8]**

## R_tmux_escape — How long does tmux hold an Escape, and which form of the key does it not hold?

- An ESC alone tmux holds for the server option `escape-time`, as a sequence may follow: 500 ms by default up to 3.4, 10 ms from 3.5 on. **[src, `options-table.c` at 3.4, 3.6 and 3.8; verified 2026-12-25, 501 ms in tmux 3.2a and 3.3a]**
- From 3.6 on, it holds one for at least 500 ms, whatever `escape-time` says, while the terminal owes it an answer, or for 5 s if none comes. It asks as it attaches, and for the colours, OSC 10 and 11, again at a resize more than 30 s after it last asked. qtermwidget doesn't answer OSC 10. **[src, `tty_keys_next`, `tty_repeat_requests` and `tty_start_timer_callback`; verified 2026-12-25, tmux 3.6 and 3.8, a client that answers as qtermwidget, and for 3.8 one that answers neither: 501 ms after an attach and after a resize, 10 ms later on]**
- 3.8 also asks for the size in pixels, `CSI 14 t`, of a terminal whose pty has none, and with no answer holds every ESC 500 ms, without end. **[src, `tty_resize`; verified 2026-12-25, tmux 3.8]**
- A key that comes while it holds an ESC it takes for Alt and that key: ESC, and J 100 ms later, reach the pane as `ESC j`. **[verified 2026-12-25, tmux 3.2a, 3.3a, 3.6 and 3.8]**
- `CSI 27 ; 1 u`, Escape as an extended key, it takes at once, whatever `extended-keys` says, and gives the pane ESC; a J 100 ms later stays a J. **[verified 2026-12-25, same]** It reads such keys from 3.2 on, and asks for XTVERSION, `CSI > q`, as it attaches from 3.2 on as well; 3.1c does neither. **[src, `tty-keys.c` and `tty.c` at 3.1c, 3.2 and 3.8]**
- Its questions as it attaches: 3.1c `CSI c`, `CSI 1337 n`; 3.2a and 3.3a `CSI > c`, `CSI > q` alone, and then it places the cursor, `CSI 2 ; 1 H`; 3.4, 3.5a, 3.6 and 3.8 `CSI c`, `CSI > c`, `CSI > q` and more; master, for 3.9, `CSI > c`, `CSI > q`, then OSC 7501 among more, and `CSI c` last. **[verified 2026-12-25, `attach` in a pty, in podman, 3.8 on Fedora 45; master at 0731f0d]**
- Horda opens no terminal in 3.1c: it refuses `unbind -q` in `horda/tmux.conf`, `usage: unbind-key [-an] [-T key-table] key`; 3.2a takes it. **[verified 2026-12-25, `shell.attach` in podman, 3.1c of Debian 11, 3.2a of Ubuntu 22.04]**

## R_tmux_scrolling — How does a terminal that shows tmux scroll back?

- tmux draws on the terminal's screen for programs (`smcup`), of which qtermwidget keeps no history: of `seq 1 300` in a pane, nothing reached it, nor at the next attach. **[verified 2026-12-17, tmux 3.8, qtermwidget 2.5.0, in a Fedora 45 container, offscreen]**
- With `mouse on`, a wheel event that the terminal sends tmux puts it into copy mode, scrolled back through the pane's history. **[verified 2026-12-14, tmux 3.8, in VTE 0.84.1]**
- There each wheel event that tmux gets scrolls 5 lines: `send-keys -X -N 5 scroll-up`. **[verified 2026-12-14, tmux 3.8, `list-keys -T copy-mode`]**
- With `terminal-overrides ',xterm-256color:smcup@:rmcup@'` and the status bar off, tmux draws on the normal screen, and the lines that scroll off go into the terminal's history only where tmux scrolls the screen line by line; a fast output it redraws instead. Of the 270 lines that `seq 1 300` scrolled off in one go, none reached qtermwidget's history; printed one every 20 ms, every one did. Each attach puts the whole screen there once more. **[verified 2026-12-17, tmux 3.8, qtermwidget 2.5.0, in a Fedora 45 container, offscreen]**

## R_lazygit — What does lazygit do with its folder, its processes and its end?

- Run in a folder inside a repository, it opens the repository, and its own folder becomes the repository's top one; outside one, it asks `Not in a git repository. Create a new git repository? (y/N)`. **[verified 2026-12-15, lazygit 0.57.0, `/proc/<pid>/cwd`]**
- `-p` takes the repository's own folder: given a folder inside it, lazygit ends with 1, saying `… is not a valid git repository`. **[verified 2026-12-15, same]**
- Idle, also with a diff of 20,000 lines shown, it has no processes under it. **[verified 2026-12-15, same]**
- `q` ends it with 0. **[verified 2026-12-15, same, by the session that ended with it]**

## R_git_worktrees — Where do git, Claude Code and VS Code put a worktree, and what does git do when one is deleted?

- git has no default place: `git worktree add` takes any path. **[verified 2026-12-18, git 2.56.1]**
- `claude --worktree fix` makes `.claude/worktrees/fix` at the repository's root, on a new branch `worktree-fix`, and opens the one that is there if the name is taken. It starts from the remote's default branch, or from the local `HEAD` with the setting `worktree.baseRef` at `head`. `.worktreeinclude` names ignored files to copy into it. When Claude Code ends, it deletes one without changes by itself, or asks. **[docs, code.claude.com/docs/en/worktrees, 2026-12-18]**
- code-server's git extension makes `<project>.worktrees/<branch>` beside the project. **[src: code-server 4.151.0, `extensions/git/dist/main.js`; what its prompt offers not tried]**
- `git worktree list --porcelain` names the main worktree first, also when run in another. One whose folder was deleted by hand stays listed, with a line `prunable`, and `git worktree add` refuses its path; `git worktree remove` takes it off the list. **[verified 2026-12-18, git 2.56.1]**
- `git worktree remove` refuses one with changed or untracked files, or with submodules, unless `--force`; a locked one also then. Ignored files it deletes without a word, and it leaves the branch, whose commits a new worktree on it has again. It deletes the folder also while a program runs in it. **[verified 2026-12-18, same]**
- `git branch -d` refuses a branch that isn't merged into `HEAD`. **[verified 2026-12-18, same]**
- A worktree inside the project is untracked to it: `git status` there says `?? .claude/`, unless ignored. **[verified 2026-12-18, same]**
- git takes `fix;rm` and `$(rm)` for parts of a branch's name; not a space, `..` or `.lock` at its end. **[verified 2026-12-18, same]**

## R_opencode_path — Where does OpenCode's installer put it, and which login shells find it there?

- It installs into `~/.opencode/bin`, and adds that folder to the PATH in the first file of the user's shell, by `$SHELL`, that exists: for bash `~/.bashrc`, `~/.bash_profile`, `~/.profile` and then XDG's; for zsh `~/.zshrc` and the like; for fish `fish_add_path` in `~/.config/fish/config.fish`. **[src, opencode.ai/install, read 2026-12-17]**
- Ubuntu's `~/.bashrc` returns at its start unless the shell is interactive, and its `~/.profile` reads it: with that line at its end, `bash -l -c "command -v opencode"` finds none, `bash -i -c` finds it. **[verified 2026-12-17, Ubuntu 26.04's `/etc/skel`]**
- Fedora's `~/.bashrc` has no such return, and its `~/.bash_profile` reads it: a login bash finds it. **[verified 2026-12-17, Fedora 45's `/etc/skel`, in a container]**
- fish finds it as a login shell, also when the folder is in `fish_user_paths` rather than `config.fish`. **[verified 2026-12-17, fish 4.2.1]**
- `opencode --continue` takes up the last session. **[verified 2026-12-17, OpenCode 2.5.1, `--help`]**

## R_touchpad_scrolling — What do GTK, VTE, WebKit, Qt and VS Code make of a touchpad's scroll?

- GTK gives a touchpad's scroll in pixels, and a mouse wheel's in clicks: `Gtk.EventControllerScroll.get_unit()` is `SURFACE` or `WHEEL`. **[docs, `GdkScrollUnit`; verified 2026-12-14, GTK 4.24.2, mutter 51.2]**
- VTE takes each of those pixels for a click. 20 px send a program that asked for the mouse, as tmux with `mouse on` does, 20 wheel events, where a click sends 1; without one, they scroll back 120 rows, as 20 clicks do. **[verified 2026-12-14, VTE 0.84.1]**
- VTE divides them by the cell's width and height since "widget: Make smooth scrolling slower" (vte#2720), on master and the 0.84 branch on 2026-12-05, a day after 0.84.3 and after the development release 0.85.0. **[src: `src/widget.cc`, `Widget::event_scroll`, commits 332fe1c2 and abe46ac2]**
- WebKitGTK gives a page a `deltaY` of 2.5 times a touchpad's pixels, but a `wheelDeltaY` of 120 times, as if each pixel were a click: for 2 px, 5 and -240. A click gives `deltaY` `pow(view height, 2/3)`, 93 in a view 950 px high, and `wheelDeltaY` -120. The zoom changes neither. **[src: WebKit main, `WebKitWebViewBase.cpp` `handleScroll`, `Scrollbar::pixelsPerLineStep`; verified 2026-12-14, WebKitGTK 2.54.3]**
- VS Code reads `wheelDeltaY / 120` if the event has it, else `-deltaY / 40`, and scrolls 50 px for each. In WebKitGTK, 20 px of touchpad scroll its editor 1000 px and a click 50 px; without `wheelDeltaY`, 70 px and 117 px. **[src: code-server 4.150.0, `workbench.js`, `StandardWheelEvent` and `_onMouseWheel`; verified 2026-12-14, code-server 4.150.0, WebKitGTK 2.54.3]**
- Qt's Wayland gives a touchpad's scroll a `pixelDelta` of its pixels, an `angleDelta` of 12 times that, and a scroll phase; a wheel's click an `angleDelta` of 120, a `pixelDelta` of 10 and `NoScrollPhase`. **[verified 2026-12-15, Qt 6.12.1, mutter 51.2]**
- Qt WebEngine reads a wheel event's angle alone: a page gets `wheelDeltaY` of the angle and `deltaY` of 60 px for each 120 of it, `wheelScrollLines` lines of 20 px. 20 px of touchpad give `deltaY` 120 and `wheelDeltaY` -240, so a page scrolls 6 times as far as the finger went and VS Code reads two clicks; a click gives 60 and -120. **[verified 2026-12-15, Qt WebEngine 6.140.0]**
- A `QWheelEvent` sent to the window's `QWindow` in place of the compositor's, with the angle of 2 for each pixel, reaches the page as 20 px of `deltaY` and -40 of `wheelDeltaY` for 20 px of touchpad. **[verified 2026-12-15, same]**
- Sent so to anything but a page, it reaches the widget under the pointer alone: a label in a `QScrollArea` ignores it, and the scroll area never sees it. **[verified 2026-12-15, Qt 6.12.1, Horda's tests]**

## R_logind_sleep — What does logind say around a suspend?

- `PrepareForSleep` on `org.freedesktop.login1.Manager`, object `/org/freedesktop/login1`, from `org.freedesktop.login1` on the system bus: with true before the suspend, with false once the computer woke up. **[docs, org.freedesktop.login1(5)]**

## R_gpu_memory — Where does the memory of an integrated GPU show, and why does it stay used?

- `GPUActive` and `GPUReclaim` in `/proc/meminfo` count the pages that TTM, the memory manager of amdgpu and other drivers, took from the RAM for GPU buffers: Active while a buffer holds them, Reclaim while they wait in TTM's pool for the next buffer. **[src: `fs/proc/meminfo.c`, `drivers/gpu/drm/ttm/ttm_pool.c`, Linux master of 2026-04-15; added in "mm: add gpu active/reclaim per-node stat counters (v2)", 2026-04-07]**
- A freed buffer's write-combined and uncached pages go into the pool, not back to the system; on x86, cached pages go back. The pool keeps up to half of each NUMA node's RAM, unless the `ttm` module's `page_pool_size`, in pages, says otherwise. **[src: same, `ttm_pool_select_type`, `ttm_pool_mgr_init`]**
- The pool belongs to no process: what it holds stays after the program that freed it has ended. **[src: same]**
- A new buffer takes a fresh page of the largest size it can before it looks at the pool's smaller pages, so the pool can hold more than was ever in use at once. **[src: same, `__ttm_pool_alloc`]**
- A shrinker, `drm-ttm_pool`, empties the pool when the kernel reclaims memory. `echo 2 | sudo tee /proc/sys/vm/drop_caches` took `free`'s used from 16 GiB to 3.1 GiB, with `GPUReclaim` at 13.4 GiB before. **[src: same; verified 2026-12-14, amdgpu on a Renoir iGPU]**
- `MemAvailable` leaves the pool out, so `free` counts it as used and not as available, though the shrinker would free it. **[src: `mm/show_mem.c`, `si_mem_available`]** Whether it frees it in time when memory runs short: **[unverified]**
- `/proc/<pid>/fdinfo/<fd>` of an open GPU device lists the buffers of that client; amdgpu's `drm-memory-gtt` and `drm-memory-vram` say how much is resident, in KiB. A buffer shared with another process counts in both, `drm-shared-<region>` says how much is shared, and duplicated fds have the same `drm-client-id`. **[src: `drivers/gpu/drm/amd/amdgpu/amdgpu_fdinfo.c`; docs: `Documentation/gpu/drm-usage-stats.rst`]**

## R_adw_tab_bar — What do `Adw.TabBar` and `Adw.TabView` do with tabs that don't fit, or that move?

- `Adw.TabBar` shows its tabs on one row, and scrolls them when they don't fit, which `is-overflowing` tells. None of its properties wraps them onto more rows. **[docs; verified 2026-12-14, libadwaita 1.10.0, its properties]**
- Dragged along the bar, a tab moves there, with no code of the app's. **[verified 2026-12-14, libadwaita 1.10.0, mutter 51.2]**
- `TabView.reorder_backward()` and `reorder_forward()` move a page one place, never past a pinned one, and a pinned one never past the unpinned ones. **[docs; verified 2026-12-14, libadwaita 1.10.0]**
- `TabView.reorder_page()` of an unpinned page to a place among the pinned ones is a programmer error. **[docs]**
- Dragged well out of the bar, a tab leaves the `TabView` until it is dropped: its child is unmapped and unrealized, and realized again when it is back. 30 px down from a bar 40 px high is not far enough; 300 px is. **[verified 2026-12-14, libadwaita 1.10.0, mutter 51.2]**
- Dropped on the bar, it goes where it was dropped; elsewhere in the window, last. **[verified 2026-12-14, same]**
- Dropped outside the window, the `TabView` emits `create-window`. Without a handler, libadwaita logs "AdwTabView::create-window handler must not return NULL" and puts the tab back where it was. **[verified 2026-12-14, same]**

## R_gtk_drag — How do clicks and drags reach widgets of an app's own in a title bar?

- `Adw.WrapBox` lays its children out as words in a line of text: each as wide as it would like, and on the next line when it doesn't fit. **[docs, since libadwaita 1.7; verified 2026-12-14, libadwaita 1.10.0]**
- A `Gtk.DragSource` starts a drag only if the pointer moves past the threshold at least 100 ms after the press: a quicker drag drags nothing. **[src: GTK 4.24.2, `gtk/gtkdragsource.c`, `MIN_TIME_TO_DND`; verified 2026-12-14, GTK 4.24.2, mutter 51.2]**
- Within one program, a `Gdk.ContentProvider.new_for_value()` of a GObject reaches a `Gtk.DropTarget` for its type as that very object, also through mutter's drag and drop. **[verified 2026-12-14, same]**
- A `Gtk.GestureClick` that claims a press cancels the gestures of the widgets inside, so a `Gtk.Button` there never clicks. **[verified 2026-12-14, GTK 4.24.2]**
- Grouped with it by `Gtk.Gesture.group()`, a `Gtk.DragSource` on the same widget still drags after the claim. **[docs; verified 2026-12-14, same]**
- Right after a `TabView` moves or closes a page, a widget's `compute_bounds()` gives its place before the change; the new one comes once the main loop has laid the window out again. **[verified 2026-12-14, same]**
- `Gtk.WindowHandle` moves the window when dragged, and maximizes it on a double click, as a title bar does. `Gtk.WindowControls` shows the buttons that the desktop puts on its side, and `empty` tells when there are none. **[docs]**
- A right click on a `Gtk.WindowHandle` opens the window's menu: GNOME Shell's, which has the keyboard until it closes, as the window is then not active. Plain `mutter --headless` shows none. **[verified 2026-12-15, gnome-shell 50.1 and GTK 4.22.4 on Ubuntu 26.04; mutter 51.2 and GTK 4.24.2]**
- A tab that let a right click through to the `Gtk.WindowHandle` took no more clicks once that menu was closed by a click beside it. `gnome-shell --headless` doesn't do so, whether the click lands on the page or on another tab, and the right button is held for 0.5 s or not. **[seen by the owner on their GNOME desktop, 2026-12-15; not reproduced 2026-12-15, gnome-shell 50.1 and GTK 4.22.4 on Ubuntu 26.04]**
- While an autohide `Gtk.Popover` is open, the rest of its window gets no pointer events: a click beside the popover only closes it. **[verified 2026-12-15, GTK 4.24.2 and mutter 51.2; GTK 4.22.4 and gnome-shell 50.1]**

## R_gnome_app_icon — Where does GNOME take a window's icon from?

- From the desktop entry it matched the window to: the dash, Alt+Tab and the overview show that entry's `Icon`. A window matched to none gets the generic `application-x-executable`. **[src: gnome-shell 50.0, `src/shell-app.c`]**
- Never from the window itself. Mutter implements no `xdg-toplevel-icon-v1`, the protocol through which GTK 4.20 and later send the icon of `Gtk.Window.set_icon_name()`, and GNOME Shell's maintainers decline to show window icons (mutter issue 4100). The X11 fallback went in GNOME 46. **[src: mutter 50, gnome-shell MR 3056; verified 2026-12-14, Ubuntu 26.04's libmutter-18 names no such interface, while its GTK 4.22 does]**
- On Wayland, the window's app id, which GTK takes from the `GApplication`'s id, is looked up as an entry's `StartupWMClass`, then as the entry's file name, `<app id>.desktop`, among those in `$XDG_DATA_HOME/applications` and `$XDG_DATA_DIRS`. **[src: gnome-shell 50.0, `src/shell-window-tracker.c`; mutter 50.0, `meta-wayland-xdg-shell.c`]**
- An entry that appears while the window is open is matched to it, after GNOME Shell's 5 seconds of waiting for more changes. **[src: gnome-shell 50.0, `src/shell-app-system.c`, `src/shell-app-cache.c`, since 43.1; verified 2026-12-14, `gnome-shell --headless` 50.1 on Ubuntu 26.04: `org.gnome.Shell.Introspect` named Horda's window `window:1` for 6 s, then `local.Horda.desktop`, at once on the next start, and the dash showed the entry's icon]**
- An entry with `NoDisplay=true` is matched as well; one with `Hidden=true` isn't. **[src: GLib, `gio/gappinfo.c`]**
- `Icon` may be an absolute path, and GIO makes a file icon of it, which GNOME Shell loads as SVG by its suffix. **[docs: desktop entry spec; src: GLib `gio/gdesktopappinfo.c`, gnome-shell `src/st/st-icon-theme.c`]**
- GIO splits `Exec` by a shell's quoting: a path in double quotes, with `"`, `` ` ``, `$` and `\` escaped by a backslash, stays one word. **[docs: desktop entry spec; verified 2026-12-14, Ubuntu 26.04's GLib]**
- GIO refuses an entry whose `Exec` names a program it can't find, and looks for it before it replaces the field codes: a `%` in the path, which the spec says to double, makes the entry unusable either way. **[src: GLib, `gio/gdesktopappinfo.c`; verified 2026-12-14, same]**

## R_gnome_notifications — When does GNOME Shell show a notification, and what does it tell the app that sent it?

- A banner waits in the queue while the primary monitor shows a full-screen window, or the session's presence is busy, unless the notification is critical; once the window leaves full screen, it shows. A notification of low urgency never shows a banner, only in the list under the clock. **[src: gnome-shell 51.2, `js/ui/messageTray.js` `_updateState`, `_onNotificationRequestBanner`, read out of Fedora 45's `libshell-51.so`]**
- Do Not Disturb, `show-banners` off in `org.gnome.desktop.notifications`, or off for the app, keeps back every banner but a critical one. **[src: same, `_onNotificationRequestBanner`, `NotificationApplicationPolicy`]**
- A banner hides after 4 s; a critical one stays until the user closes it or the app does. **[src: same, `_showNotificationCompleted`, `NOTIFICATION_TIMEOUT`]**
- A normal notification from `notify-send` didn't show over a full-screen YouTube video, and a critical one did. **[seen by the owner on their GNOME desktop, 2026-12-17]**
- Through `org.freedesktop.Notifications`, the `desktop-entry` hint names the app, which gives the notification the entry's name and icon; the urgency hint is a byte, 0 low, 1 normal, 2 critical. **[src: gnome-shell 51.2, `js/ui/notificationDaemon.js` `FdoNotificationDaemon.NotifyAsync`, `_getApp`]**
- The title is plain text: GNOME Shell escapes it, newlines made spaces. The body is markup: `<b>`, `<i>`, `<u>` and the five entities, any other `<` and `&` escaped. A web address in the body is underlined, and a click on it opens it. **[src: same, `js/ui/messageList.js`, `js/misc/util.js` `fixMarkup`]**
- A click on a notification with a `default` action sends `ActivationToken`, with a token for the focus, and then `ActionInvoked` with `default`, to the app that sent it alone; the notification then closes, and `NotificationClosed` follows. Without a `default` action, a click starts or shows the app. **[src: same, `notificationDaemon.js` `_emitActivationToken`, `_emitActionInvoked`; `messageTray.js` `Notification.activate`]**
- Once the app's name leaves the bus, its notifications go, if the server knows its desktop entry. **[src: same, `FdoNotificationDaemonSource._onNameVanished`]**
- A `Gio.Notification` goes to `org.gtk.Notifications` instead, which takes only an app with a desktop entry, and whose click activates an action of the app through `Shell.App.activate_action`. **[src: same, `GtkNotificationDaemon`, `GtkNotificationDaemonAppSource`]**
- GDBus delivers those signals to a subscription that names the server's well-known name as the sender. **[verified 2026-12-17, GLib 2.90 and PyGObject 3.58, a stand-in server on a bus of its own]**
- Given that token in `XDG_ACTIVATION_TOKEN`, Qt's Wayland sends it as `xdg_activation_v1.activate` for the window's surface. **[verified 2026-12-17, Qt 6.12.1 and mutter 51.2 headless, `WAYLAND_DEBUG=client` during Horda's test of the click]**

## R_mac_keys — What does a Mac's keyboard send, and what does Qt make of it there?

- An Apple keyboard sends ⌘ as the USB HID usage Left GUI and Option as Left Alt, which is what a PC's keyboard sends for its Windows key and its Alt key: a VM in UTM or Parallels gets Super and Alt for them, in their order on the Mac's keyboard, where ⌘ is beside the space bar and Alt is on a PC's. **[docs, USB HID Usage Tables, Keyboard page: 0xE2 Left Alt, 0xE3 Left GUI]**
- Qt on macOS reports ⌘ as `ControlModifier` and the Control key as `MetaModifier`, unless `AA_MacDontSwapCtrlAndMeta`: ⌘C in Horda's terminal sent Ctrl+C. **[docs, Qt 6 `Qt::KeyboardModifier`; verified 2026-12-21, owner, macOS 27.3 in UTM, Homebrew's PySide]**
- Option with a digit types a character, ™ for Option+2 on a US layout, and Horda's Alt with a digit found no digit: `nativeScanCode()` tells nothing on macOS, `nativeVirtualKey()` gives the key's `kVK_` code. **[docs, Qt 6 `QKeyEvent`; verified 2026-12-21, owner, same]**
- ⌘⌥W comes to Horda as Ctrl+Alt+W with the key W, not as the ∑ that Option+W types. **[verified 2026-12-21, owner, same]**
- `kVK_ANSI_1` to `kVK_ANSI_9` are 0x12, 0x13, 0x14, 0x15, 0x17, 0x16, 0x1A, 0x1C and 0x19, `kVK_ANSI_0` 0x1D, `kVK_ANSI_LeftBracket` 0x21 and `kVK_ANSI_RightBracket` 0x1E: Horda's ⌘1 to ⌘9, ⌘0, ⌘⇧[ and ⌘⇧] find their keys by them. **[src: HIToolbox's `Events.h`; verified 2026-12-21, owner, macOS 27.3 in UTM, Horda's keys]**
- With the preferences' switch on, ⌃Tab and ⌃⇧Tab don't change Horda's tabs, also with UTM's keyboard capture on. Why is unknown: a guess is macOS's own keyboard navigation, which moves the focus between groups of controls with ⌃Tab, so that Qt never reports the key. **[verified 2026-12-21, owner, macOS 27.3 in UTM; the why unverified]**
- Terminal changes its tabs with ⌘1 to ⌘9 and with ⌥⌘1 to ⌥⌘9 alike, though its Window menu names the latter; Mail shows a mailbox with ⌘1 to ⌘9 and the message viewer with ⌘0. **[verified 2026-12-21, owner, macOS 27.3]**

## R_gnome_keys — Which keys does GNOME keep from the windows?

- Its defaults take Alt+Tab, Alt with the key above Tab, Alt+Escape, Alt+Space, Alt+F2, Alt+F4 to Alt+F8, Alt+F10 and Alt+Print. **[verified 2026-12-14, gnome-shell 50.1 on Ubuntu 26.04, `GSETTINGS_BACKEND=memory gsettings list-recursively`]**
- And Ctrl+Alt with the arrows, Tab, Escape, Delete, T or F1 to F12, and Ctrl+Shift+Alt with the arrows or R. Alt with a letter or a digit, also with Shift, is left to the windows. **[verified 2026-12-14, same]**

## R_headless_keys — How can a test press keys without a screen?

- `mutter --headless --wayland` takes key codes through D-Bus, `org.gnome.Mutter.RemoteDesktop`, and GTK and WebKit see ordinary key presses. **[verified 2026-12-13, mutter 51.2]**
- It has no keyboard until the first key arrives, and until then no window becomes active. **[verified 2026-12-13, same]**
- It moves the pointer only by `NotifyPointerMotionRelative`, and a click that comes before the window has taken in the moves goes nowhere. **[verified 2026-12-14, mutter 51.2]**
- It doesn't speed the moves up: from the top left corner, twenty moves of (35, 30) put the pointer at (700, 600). **[verified 2026-12-14, same]**
- It has no pointer until the first pointer call either: `ensure_virtual_device` makes it then. If that call is the first move of a click, the window sometimes gets none of the click, neither the moves nor the button; a second click gets there. **[src: `src/backends/meta-remote-desktop-session.c`, mutter 51.2; verified 2026-12-14, same]**
- On its virtual monitor of 1400 × 950, a window of 1280 × 800 may reach below the screen, and the pointer stops at its edge: a click meant for the bottom of the window lands higher up. **[verified 2026-12-14, mutter 51.2]**
- A window that just opened is still on its way to its place, about the first second: a window of 1280 × 800 came to rest 75 px from the top, the middle of the screen, from up to 59 px higher. A test that reads where the pointer is in the window and then moves it there misses by as much as the window moved in between; clicks a second later land. **[verified 2026-12-15, mutter 51.2]**
- A window that covers more than 80% of the screen mutter maximizes as it opens, and one that would again as it is no longer maximized, it makes smaller, the same shape at 80% of the screen or less: on the monitor of 1400 × 950, Qt's window of 1360 × 800 opened at 1400 × 950, and came to 1252 × 736. One that Qt opened maximized had its own 1360 × 800 the first time, and 1252 × 736 from the second on. **[src: `src/core/place.c` and `src/core/window.c`, `MAX_UNMAXIMIZED_WINDOW_AREA`, mutter 51.2; verified 2026-12-31, same, Qt 6.12.1, Fedora 45 container]**
- `showMaximized()` in place of `show()` paints the window maximized from the first frame, with no size before it. **[verified 2026-12-31, same]**
- `showMinimized()` leaves `isMinimized()` true only until mutter answers; after that, Qt's Wayland says the window is as before, maximized or not. **[verified 2026-12-31, same]**
- `NotifyPointerAxis` with flag 4, a finger, reaches GTK as a touchpad's scroll, in as many pixels as it says; flag 1 lifts the fingers. `NotifyPointerAxisDiscrete` on axis 0 reaches it as clicks of the wheel, down for a positive count. **[docs, mutter's `org.gnome.Mutter.RemoteDesktop.xml`; verified 2026-12-14, mutter 51.2, GTK 4.24.2]**
- A click may reach the window after a key sent later: `NotifyPointerButton` down and up, then `NotifyKeyboardKeycode` for Shift, came to Qt as the press, Shift, and the release, the release without Shift. Two clicks 0.3 s apart are a double click. **[verified 2026-12-16, mutter 51.2, Qt 6 on Fedora 45]**
- Two clicks sent one right after the other come 1 to 4 ms apart by mutter's stamps, or in the same millisecond, as when it works off several at once; and Qt takes the second press for a double click only if its stamp is later than the first's, not the same. **[src: `src/gui/kernel/qguiapplication.cpp`, `timestampDelta > 0`, Qt 6.10.2 and 6.12.1; verified 2026-12-18 with mutter stopped while four button events queued up, then let go: 31 of 50 pairs had one stamp, and each of those came as two single clicks, mutter 50.1 with Qt 6.10.2 and mutter 51.2 with 6.12.1]**
- So can a key sent right after it: Shift held, `NotifyPointerButton` down and up, and Shift let go came to Qt as the press, the let-go Shift, and the release, the release with Shift all the same. **[verified 2026-12-17, mutter 51.2, Qt 6.12.1, Fedora 45 container]**
- `QGuiApplication.keyboardModifiers()` are those of the last key or click that Qt took in, so after such a release no Shift while it is held; `queryKeyboardModifiers()` asks the platform for the keys held now. **[docs, Qt 6 `QGuiApplication`; verified 2026-12-16, same]**
- But on Wayland that answer may be none: with Shift held and a click in qtermwidget's terminal, `queryKeyboardModifiers()` said `NoModifier` where `keyboardModifiers()` said Shift. **[verified 2026-12-17, mutter 51.2 headless, Qt 6.12.1's Wayland plugin]**
- `gnome-shell --headless` takes the same calls. It opens its overview a few seconds after it starts, which Escape closes, and again whenever the pointer reaches the top left corner, unless `org.gnome.desktop.interface enable-hot-corners` is false: under `GSETTINGS_BACKEND=keyfile`, set in `$XDG_CONFIG_HOME/glib-2.0/settings/keyfile`. **[verified 2026-12-15, gnome-shell 50.1 on Ubuntu 26.04]**
- GTK's Broadway backend garbles keys sent to a web page: typed text lands in the wrong order and shortcuts are lost. **[verified 2026-12-13, GTK 4.24.2]**

## R_virsh_lists — What does `virsh` print when it lists VMs, their addresses and their hostnames?

- `virsh list --all --uuid --name` prints a UUID, a space and the name per VM, then an empty line. **[verified 2026-12-13, libvirt 12.6.0, its test driver]**
- `--inactive` and `--state-running` narrow the list down; with `--uuid` alone there is nothing to translate in it, unlike the state in the usual table. **[verified 2026-12-13, same]**
- If it can't reach libvirt it prints an empty line and `error:` lines to stderr, and exits with 1. **[verified 2026-12-13, same]**
- `virsh domifaddr` prints a table with addresses like `192.168.122.3/24`. `--source lease` knows only addresses that libvirt gave out, `--source arp` any that the host has seen, with `/0`. **[verified 2026-09-21, in the virtui project]**
- `virsh domhostname <vm> --source agent` asks the VM's guest agent, `--source lease` libvirt's DHCP leases; each prints the hostname and an empty line. The lease's is the Hostname column of `virsh net-dhcp-leases default`, the name that the VM sent when it asked for its address. **[verified 2026-12-14, libvirt 12.6.0, a VM on the network `default` with a guest agent]**
- For a VM that is off it prints `error: failed to get hostname` and the reason to stderr, and exits with 1. **[verified 2026-12-14, libvirt 12.0.0]**
- `virsh domstats --cpu-total --list-running` prints, for each running VM, `Domain: '<name>'`, a line `  cpu.time=<n>` among others, and an empty line; with no VM running, an empty line alone. The time is in nanoseconds: a VM with one process that never sleeps gained 0.99 to 1.0 s in each second, an idle one 0.01 to 0.07 s. **[verified 2026-12-18, libvirt 12.6.0, Fedora 45 in a VM]**
- All that a host is asked for its report, once, takes 80 ms of its CPU time, libvirt's daemons' included, 20 ms of it for `domstats`, `/proc/uptime` and the count of cores: at one report every two seconds, 0.04 of a core. **[verified 2026-12-18, same, on a computer that is a VM itself]**

## R_virsh_shutdown — What does `virsh shutdown` do to a VM?

- It asks the VM's system to shut down, and returns as soon as it asked, rather than once the VM is off. The system may ignore the request; the disks are left in a stable state, unlike after `virsh destroy`, which pulls the power cord. **[docs, libvirt's `virDomainShutdown`, python3-libvirt 12.0.0]**
- Without `--mode`, the hypervisor picks how it asks, among them ACPI's power button and the guest agent. **[docs, virsh(1), libvirt 12.0.0]**
- It prints `Domain '<vm>' is being shutdown` and an empty line, and exits with 0. A VM that doesn't run makes it print `error: Failed to shutdown domain` and the reason to stderr, and exit with 1. **[verified 2026-12-14, libvirt 12.0.0, its test driver]**

## R_qemu_ga_files — Can a host read a file in its VM through the VM's guest agent?

- The agent's `guest-file-open`, given a `path` and the `mode` `r`, answers a handle; `guest-file-read`, given the handle and a `count`, answers the bytes in base64 as `buf-b64`, with `count` and `eof`; `guest-file-close` lets the handle go. **[verified 2026-12-14, qemu-guest-agent 11.1.3 on Fedora 45 and 10.2.1 on Ubuntu 26.04, on a socket of its own rather than a VM's port]**
- Neither blocks any of the agent's commands as shipped: Fedora's `/etc/sysconfig/qemu-ga` has its `--block-rpcs` line for the file commands commented out, and Ubuntu's service starts `qemu-ga` without arguments. Both read `/etc/ssh/ssh_host_{ed25519,ecdsa,rsa}_key.pub`, and open the private key as readily. **[verified 2026-12-14, same, as root and without SELinux]**
- On Fedora, SELinux runs `/usr/bin/qemu-ga` as `virt_qemu_ga_t` and labels the host keys, private and `.pub` alike, `sshd_key_t`. The one rule that lets `virt_qemu_ga_t` read them hangs on the boolean `virt_qemu_ga_read_nonsecurity_files`, off as shipped, and covers every file type that isn't security-related. **[verified 2026-12-14, selinux-policy-targeted 45.28, read from the policy with seinfo and sesearch]**
- So in a Fedora VM, `guest-file-open` of a host key answers `failed to open file '<path>' (mode: 'r'): Permission denied`. With `setsebool virt_qemu_ga_read_nonsecurity_files 1` it reads the `.pub` file, and the private key as well. A copy of the `.pub` file in a folder of its own under `/etc` is `etc_t`, which the agent reads with the boolean off. **[verified 2026-12-14, Fedora 45's cloud image, qemu-guest-agent 11.1.2]**
- Ubuntu's qemu-guest-agent comes with no AppArmor profile, nor do apparmor-profiles and apparmor-profiles-extra have one; in a VM, the agent reads the host keys as shipped. **[verified 2026-12-14, Ubuntu 26.04's cloud image]**
- `virsh qemu-agent-command <vm> '<json>'` sends one such command to the VM's agent. virsh(1) counts it among the hypervisor-specific commands whose use it "strongly discourages". **[docs, virsh(1), libvirt 12.0.0]**
- The first such command in a run of the VM taints it: libvirtd logs `Domain id=<n> name='<vm>' uuid=<uuid> is tainted: custom-ga-command`, once, however many follow. `virsh domhostname --source agent` taints nothing. **[verified 2026-12-14, libvirt 12.0.0]**

## R_libvirt_spoofing — Can a VM take another VM's address on libvirt's network, and what does `clean-traffic` stop?

- On the network `default` without a filter, a VM that adds another VM's address to its interface and announces it by gratuitous ARP moves the host's ARP entry for that address to its own MAC, and ssh from the host to the address reaches it. **[verified 2026-12-15, libvirt 12.0.0 and Linux 7.0 on the host, Fedora 45's and Ubuntu 26.04's cloud images]**
- `clean-traffic` drops what the VM's port sends from a MAC other than the VM's, an IPv4 packet or an ARP whose sender address isn't in `$IP`, and any frame but IPv4 and ARP, IPv6 among them. It lets UDP from `0.0.0.0` out, as DHCP requests are, and has no rule about answering DHCP. **[src: `/usr/share/libvirt/nwfilter/clean-traffic.xml` and the filters it names, libvirt 12.0.0]**
- `virsh update-device <vm> <file> --live`, with the interface's XML and a `<filterref>` in it, puts the filter on a running VM. **[verified 2026-12-15, same]**
- Without `<parameter name='IP' value='…'/>`, `$IP` is the first IPv4 address the port sends from once it is made, at the VM's start or a hot-plug. libvirt takes one that another VM's filter has, learned or given: a VM started with another VM's address got it, and ssh from the host to that address reached it. **[verified 2026-12-15, same]**
- That first address can come from the initramfs: Ubuntu 26.04's cloud image takes a DHCP lease there, before the system's own network settings, and the filter then drops whatever the system sends from another address. **[verified 2026-12-15, same]**
- With the `IP` given, a VM that announces another VM's address, from its own MAC or from the other VM's, moves neither the host's ARP entry nor the bridge's entry for that MAC (`bridge fdb show`). **[verified 2026-12-15, same]**
- libvirt takes an `IP` that another port's filter has already: with the same `IP` on two ports, either VM may use the address. **[verified 2026-12-15, same]**
- `virsh nwfilter-binding-list` prints a `Port Dev` and a `Filter` column, a line per filtered port. `virsh nwfilter-binding-dumpxml <port>` gives the owner's name and UUID, the MAC and the parameters: the `IP` if it was given, never a learned one. **[verified 2026-12-15, same]**
- The list's first two lines are its head and a line of dashes, and its last is empty, also when no port is filtered. A filter given two `IP`s lists a parameter for each. **[verified 2026-12-15, same]**
- `ip -j link show` prints each of the host's links as JSON; each port of a bridge has `master`, the bridge's name, and the bridge itself and a link of no bridge have none. **[verified 2026-12-15, iproute2 6.19.0]**
- `virsh domstats --interface --list-running` prints, for each running VM, `Domain: '<name>'` and a line `net.<n>.name=<port>` for each of its ports, in one call. **[verified 2026-12-15, libvirt 12.0.0]**
- A running VM's XML names its port, `vnet<n>`, and its bridge, `<source network='default' bridge='virbr0'/>`; the port gets a new number at each start and hot-plug. `/sys/class/net/<bridge>/brif/` lists the bridge's ports. **[verified 2026-12-15, same]**
- A VM can get a lease from dnsmasq under another VM's MAC through `clean-traffic`, which doesn't look inside a DHCP request. **[unverified]**

## R_vm_spoofing_by_hand — How do the test VMs pose as each other, get a port without a restart, or boot from another address?

What the checks of `R_libvirt_spoofing` took, on two VMs of the dev machine's own `qemu:///system`, both on `default`, with the dev machine as their host.

- Ubuntu 26.04's cloud image has no `arping`: a few lines of Python as root send the gratuitous ARP from a raw socket (`AF_PACKET`). In the background of an ssh command it dies with the session; in its foreground it runs. **[verified 2026-12-15, Ubuntu 26.04's cloud image]**
- Which VM answers at an address: `ssh <address> hostname` from the host, with `/dev/null` for the known_hosts files, beside `ip neigh show <address> dev virbr0`. **[verified 2026-12-15, same]**
- `virsh attach-device --live` with a NIC of a fixed MAC adds a port to a running VM. Ubuntu's networkd takes such a NIC by DHCP at once, through dracut's `zzzz-dracut-default.network`, unless a `.network` with `Unmanaged=yes` for that MAC is there first. `virsh detach-interface --mac` takes it away; `detach-device` with the same XML finds two matches. **[verified 2026-12-15, libvirt 12.0.0, same]**
- Ubuntu's initramfs takes a lease before the system's own network settings. Without networking in it (`omit_dracutmodules+=" systemd-networkd network systemd-network-management dyn-netconf net-lib "`, then `dracut -f`), and with the address in a `.network` under `/etc/systemd/network/` that sorts before netplan's, the VM's first packet comes from that address. It then has no address to ssh to; `virsh qemu-agent-command` with `guest-exec` still reaches it. **[verified 2026-12-15, same]**
- `virsh snapshot-revert` to a snapshot of a VM that is off reverts its definition too: a filter added with `--config` is gone after it. **[verified 2026-12-15]**

## R_ssh_jump — How does ssh reach a VM through its host?

- `-J tower` starts a second ssh for `tower` and passes neither `BatchMode` nor `ConnectTimeout` on to it, so that one may still ask for a password. **[verified 2026-12-13, OpenSSH 10.6p1]**
- The same through `ProxyCommand=ssh … -W '[%h]:%p' -- tower` works with fish as the login shell on both, and `%h` is the `HostName` given with `-o`. **[verified 2026-12-13, same]**
- With `HostKeyAlias`, ssh looks up the key under that name and not under the address, and refuses a machine there that has another key. **[verified 2026-12-13, same]**
- With `LogLevel=ERROR` the greeting that the other side can send before the login isn't printed, but a refused key or login still is. **[verified 2026-12-13, same]**
- The `ProxyCommand`'s ssh has only its own options: with `StrictHostKeyChecking=no` and `/dev/null` for the files on the outer ssh, the inner one still refuses a changed key of the host, and the outer one ends with it. **[verified 2026-12-15, OpenSSH 10.2p1]**
- ssh's last argument has no port: `ssh -G tower:8500` gives `hostname tower:8500` and `port 22`. `-p 8500` gives the port, over a `Port` of the config's `Host tower`, and `-J` does take `dev@tower:8500`. **[verified 2026-12-21, OpenSSH 10.2p1, `ssh -G`]**

## R_ssh_known_hosts — Under which name does ssh look a key up, and how can a script do the same?

- ssh looks the key up under `HostKeyAlias` in lower case: with `HostKeyAlias=Flow` it says that no key is known for `flow`. **[verified 2026-12-14, OpenSSH 10.2p1]**
- `ssh -G <host>` prints `userknownhostsfile` and `globalknownhostsfile`, each with its files, `~` expanded, split by spaces. **[verified 2026-12-14, same]**
- With two files in `UserKnownHostsFile`, the key in either lets the machine in, whichever file comes first, even when the other has another key under the same name. A `@revoked` line for the key in either refuses it. **[verified 2026-12-14, OpenSSH 10.6p1]**
- `ssh-keygen -F <name> -f <file>` exits with 0 if the file has a key for the name, 1 if not, and 255 if there is no such file. It finds hashed names too, but only as written: `Web.local` doesn't find `web.local`. **[verified 2026-12-14, same]**
- With `StrictHostKeyChecking=yes`, an unknown or changed key ends ssh with `Host key verification failed.` and 255, before it tries to log in. The message before it names the name that ssh looked the key up under. **[verified 2026-12-15, OpenSSH 10.2p1]**
- Of an option given twice, ssh keeps the first value: `-o StrictHostKeyChecking=yes -o StrictHostKeyChecking=no` checks strictly. **[docs, ssh_config(5); verified 2026-12-15, same]**
- ssh adds a key that it accepts to the first file of `UserKnownHostsFile`, and makes the file if there is none; hashed, as Ubuntu's `/etc/ssh/ssh_config` has `HashKnownHosts yes`. **[verified 2026-12-15, OpenSSH 10.2p1]**
- A `KnownHostsCommand` adds keys after the files, and one that contradicts the machine's makes ssh warn as one in a file does. `-o KnownHostsCommand=none` on the command line drops the config's. **[docs, ssh_config(5); verified 2026-12-15, OpenSSH 10.2p1]**
- With `StrictHostKeyChecking=no` and `/dev/null` as the first `UserKnownHostsFile`, ssh reads no later one: it logs in to a machine whose key another file has under the name, and at `LogLevel=ERROR` prints nothing, neither the "REMOTE HOST IDENTIFICATION HAS CHANGED" warning nor that it added the key. **[verified 2026-12-15, OpenSSH 10.2p1]**
- `UpdateHostKeys`, on unless `UserKnownHostsFile` or `VerifyHostKeyDNS` is set, adds the other keys that the machine offers after the login to `UserKnownHostsFile`, if its key was found there and not in `GlobalKnownHostsFile`. **[docs, ssh_config(5), OpenSSH 10.2p1]**

## R_ssh_escape — What does ssh make of a `~` in what it gets to send?

- With a terminal, a `~` right after a newline is ssh's own: `~.` ends the connection, `~C` opens ssh's command line. **[docs, ssh(1); verified 2026-12-14, OpenSSH 10.6p1]**
- With `EnableEscapeCommandline` and `PermitLocalCommand` in the config, `!` on that command line runs a command on the client machine, through `/bin/sh` and Horda's PATH. **[verified 2026-12-14, same]**
- The newline that ends a line of the command line is read there, so the next `~` doesn't start a line for ssh. **[verified 2026-12-14, same]**
- `-o EscapeChar=none` passes every `~` on as it is. **[verified 2026-12-14, same]**

## R_ssh_master — What do an ssh master and its clients do?

How many sessions and logins at once an sshd takes is in `tests/gateway/design/research.md`.

- A `ProxyCommand` of `ssh -o ControlMaster=no -S <socket> -W '[%h]:%p' -- tower` reaches the VM through the master of `tower` at that socket, without a connection of its own. **[verified 2026-12-15, OpenSSH 10.2p1]**
- A client ends with the remote command's exit status, as over a connection of its own. **[verified 2026-12-15, same]**
- A client given `-o ControlMaster=no` and a socket that isn't there connects by itself, and says nothing. **[verified 2026-12-15, same]**
- With a socket left behind, where no master listens, it connects by itself too, but prints `Control socket connect(<socket>): Connection refused`, also with `LogLevel=ERROR`. **[verified 2026-12-15, same]**
- A master started with `-M -S` on a socket left behind runs as a connection of its own, without a socket, and prints `ControlSocket <socket> already exists, disabling multiplexing`. **[verified 2026-12-15, same]**
- Through a master whose other side stopped answering, as its sshd's processes stopped with `SIGSTOP`, a new client waits until the master gives up after `ServerAliveInterval` × `ServerAliveCountMax`, 5 s × 3 here and 19.7 s in all; then it prints `mux_client_request_session: read from master failed: Broken pipe`, connects by itself and runs the command. **[verified 2026-12-15, OpenSSH 10.2p1, Ubuntu 26.04's cloud image]**
- A client's own `EscapeChar` decides, whatever the master's: with `none`, a `~.` that starts a line reaches the remote; with `~`, it ends that client with 255. **[verified 2026-12-15, same]**
- Beyond `MaxSessions`, a client prints `mux_client_request_session: session request failed: Session open refused by peer`, connects by itself and runs the command: of 12 at once, 10 rode the master and 2 had connections of their own, as their ports in `SSH_CONNECTION` showed. **[verified 2026-12-15, OpenSSH 10.2p1, Ubuntu 26.04's cloud image]**

## R_sftp — What does OpenSSH's SFTP server offer, and what does it leave to its client?

- It speaks version 3, and offers `posix-rename@openssh.com`, `copy-data`, `home-directory`, `limits@openssh.com` and seven more extensions. **[verified 2026-12-18, OpenSSH 10.6p1, its answer to `SSH_FXP_INIT`]**
- Fedora 45's and Ubuntu 26.04's `openssh-server` have `Subsystem sftp` in their `sshd_config`, at `/usr/libexec/openssh/sftp-server` and `/usr/lib/openssh/sftp-server`. **[verified 2026-12-18, both packages, in containers]** The cloud images have it on too. **[unverified]**
- Names go through as they are: with quotes, `$`, backquotes, line ends, a leading `-`, or bytes that aren't UTF-8. **[verified 2026-12-18, same]**
- `posix-rename@openssh.com` replaces a file that is there. **[verified 2026-12-18, same]** To another file system it says only `SSH_FX_FAILURE`. **[verified 2026-12-18, same, from `/tmp` to `/dev/shm`]**
- It makes a file or a folder with the permissions that `OPEN` or `MKDIR` gives, less its umask; a file that is there keeps its own. **[verified 2026-12-18, same]**
- It gives `STAT` size 0 for a file in `/proc`, and then its content all the same. **[verified 2026-12-18, same]**
- It runs through the login shell, so whatever that prints as it starts comes before its first answer. **[unverified]** Text before the first answer reads as an absurd length of it. **[verified 2026-12-18, `echo` before the server]**
- As one more session on a shared connection to an sshd on the same computer, 300 MiB came through at about 350 MiB/s, with 64 requests of 32 KiB under way; over a pipe, without ssh, at about 410 MiB/s. **[verified 2026-12-18, a client in Python]**
- Ubuntu 26.04's `cp`, `mv` and `rm` are GNU coreutils 9.7, and its `rmdir` is uutils 0.10.0, which has `--ignore-fail-on-non-empty` too. **[verified 2026-12-18, in a container]**

## R_sshd_boot — What does a VM's sshd do with a login while the VM boots, and after one fails?

- In Ubuntu 26.04's cloud image, sshd takes connections before anybody may log in: until `systemd-user-sessions` has run, `/run/nologin` exists, and a login ends in the VM's log with `fatal: Access denied for user <user> by PAM account configuration [preauth]`. With `BatchMode=yes` and `LogLevel=ERROR`, ssh prints nothing for it. **[verified 2026-12-15, Ubuntu 26.04's cloud image, OpenSSH 10.2p1]**
- After refused logins, sshd shuts out the address they came from: it logs `srclimit_penalise: <address>/32: activating ipv4 penalty of 20 seconds for penalty: failed authentication`, 20 seconds after two refusals here, and drops that address's connections until then, which ssh reports as `kex_exchange_identification: read: Connection reset by peer`. **[verified 2026-12-15, same]**
- Each refused login, for an unknown key or by `/run/nologin`, adds 5 seconds to what is left of the address's penalty, and from 15 on sshd shuts it out: at one try a second the fourth refusal did, for 16 to 17 seconds; at one every 3 seconds the seventh; at one every 5, 6, 8, 10 or 12 seconds none within 65 seconds. Tries during a shut-out don't prolong it. ssh then prints the reset, or nothing at all, as for a login refused by `/run/nologin`. **[verified 2026-12-30, Ubuntu 26.04's cloud image, OpenSSH 10.2p1, `LogLevel=ERROR`, `/run/nologin` made by hand]**
- sshd's socket listened 0.4 and 0.3 seconds before `systemd-user-sessions` was done, in two boots that weren't the image's first. The first boot is **[unverified]**. **[verified 2026-12-30, same]**
- The address is the host's own on the VM's network, `192.168.123.1` here, where the host itself connected. Through `ssh -W` it is the same, as the host's sshd makes the connection, so a penalty earned by one computer holds for every computer that goes through that host. **[unverified]**

## R_flatpak_app — What does Flatpak share with an app, and what does it keep from it?

- The XDG folders for state, cache and configuration point into the app's own folder, `~/.var/app/<id>/`, and the rest of the home folder looks empty but for what is shared. A start of an app in the trial wrote nothing outside that folder. **[verified 2026-12-22, Ubuntu 26.04 and Fedora 45]**
- The network is shared whole or not at all: there is no "localhost only". **[docs: docs.flatpak.org, "Sandbox Permissions Reference"]**
- `flatpak build-finish` copies the runtime's own permissions into every app on it. KDE's runtime 6.11 has `xdg-config/kdeglobals` and three names on the session bus, for KDE's look and its menu bar; `--no-inherit-permissions` refuses them. A Qt app on it ran without them on a headless GNOME; on KDE: **[unverified]**. **[verified 2026-12-26, Fedora]**
- All starts of an app share their runtime folder, so a socket or a lock there is seen by the second one. **[verified 2026-12-22, Flatpak 1.16.6]**
- `org.freedesktop.Flatpak` on the session bus lets an app start programs outside its sandbox. **[docs: same]**
- Through the sandbox work: Qt WebEngine drawing with the GPU, links through the portal and notifications **[verified 2026-12-25, a desktop with a GPU]**, and logind's signal of a wake, after which the app's ssh connections were back at once **[verified 2026-12-30, same]**.
- "Mesa: The provided filesystem timestamp for the cache is bogus!" on stderr is harmless: Flatpak dates every file of a runtime to 1970, which Mesa refuses as its driver's date, so it keeps no compiled shaders on disk and compiles them anew at each start. **[verified 2026-12-23]**
- `flatpak mask` holds an app's updates back. **[docs: docs.flatpak.org, the command reference]**
- OpenSSH's client is in the freedesktop runtime. **[src: gitlab.com/freedesktop-sdk/freedesktop-sdk, `elements/platform.bst`, master, 2026-12-22]**

## R_flatpak_page_sandbox — What sandbox does a page of Qt WebEngine get in a Flatpak?

- A program in a Flatpak can't make user namespaces, so Chromium as Qt ships it would have seccomp's filters alone there. Flathub's `io.qt.qtwebengine.BaseApp` patches it to start its zygote through Flatpak's portal, in a sandbox without the app's files; `io.qt.PySide.BaseApp` is PySide6 on top of it. **[src: github.com/flathub/io.qt.qtwebengine.BaseApp, branch 6.11, `patches/chromium-flatpak-add-initial-sandbox-support.patch`]**
- The page's process then has the runtime's and the app's files, an empty home without `~/.ssh`, a PID namespace of its own, and Chromium's filters on top of Flatpak's. It shares the app's user namespace, with no capabilities in it. From a checkout on Fedora it has an empty folder and a user namespace of its own instead (`R_qt_webengine_sandbox`). **[verified 2026-12-22, Qt WebEngine 6.11.3, in `/proc`, on Ubuntu 26.04 and on Fedora 45 with SELinux enforcing]** That the shared user namespace comes with the portal's way of showing the page's PID to the app: **[unverified]**
- Up to the BaseApp of 2026-12-22 it shares the network namespace too: the patch didn't set the portal's flag for that, `flatpak-spawn`'s `--no-network`. With the flag added by a preloaded shim, the flags of `Spawn` going from 100 to 108, the page had a network namespace with `lo` alone, and still loaded. **[verified 2026-12-22, same]**
- Chromium's filters keep such a page off the network all the same: `socket(AF_INET)`, called in its process with gdb, gave EPERM, and in the zygote, which lacks those filters, a socket. **[verified 2026-12-22, same]**
- `chrome://sandbox` doesn't show it: it says "Network namespaces: Yes" and "You are adequately sandboxed", as the patch sets that by hand for any Flatpak. **[verified 2026-12-22, same; src, the patch]**
- The patch comes from Flathub's `org.chromium.Chromium`, which had that gap too, in 159.0.8154.112, and the shim closed it there as well. **[verified 2026-12-28]**
- Reported as issue 415 of the BaseApp and 658 of `org.chromium.Chromium`, both under github.com/flathub; the patches set the flag since 2026-12-30 and 2026-12-29. **[src: pull requests 417 and 659, there]** In a Flatpak of Horda with the BaseApp of 892dd34, published on 2026-12-30, the page has a network namespace of its own with `lo` alone, and loads. **[verified 2026-12-30, Qt WebEngine 6.11.3, in `/proc`, on Ubuntu 26.04, Flatpak 1.16.6]**
- KDE's runtime has Qt WebEngine from Qt 6.12 on, in place of the BaseApp, and PySide6 too, with a copy of the patch: without the flag in its branch `qt6.12` on 2026-12-30, when merge request 447, which sets it, was open. **[src: invent.kde.org/packaging/flatpak-kde-runtime, `org.kde.Sdk.json.in`]**

## R_flatpak_engine_updates — How quickly do Chromium's fixes reach Flathub's Qt WebEngine?

- After Qt, `io.qt.qtwebengine.BaseApp` had 6.11.2 in 28 days and 6.11.3 in 6, where Fedora 44 took 15 and 47 (`R_qt_webengine_updates`). It has no 6.140. **[docs: its pull requests 407 and 409; 2026-12-22]**
- It also takes fixes from Qt's branch between Qt's releases: on 2026-12-22 those of the Chromium 140 branch, among them CVE-2026-125350, which Google says is exploited in the wild. **[docs: its pull request 414]**
- The engine doesn't say so: with these fixes and without, it names Chromium 140.0.7339.264 and fixes up to Chrome 155.0.8059.85. The hash of `libQt6WebEngineCore.so.6`, compared with the BaseApp's, tells which one a package has. **[verified 2026-12-25]**
- A BaseApp is copied into what is built on it. `io.qt.PySide.BaseApp` so has the engine of the day it was built: on 2026-12-25 still that of 2026-11-02. Both are Qt 6.11.3 with the same files, and the newer one laid over it loads a page, in the same sandbox. **[verified 2026-12-25]**

## R_flatpak_hosting — What do Flathub and GitHub ask of an app that is handed out there?

- Flathub, since 2026-05: code that AI wrote has to be disclosed, with which parts and how much, and the reviewers decide; the manifest must hold nothing that AI wrote or helped to write; no agent may open the pull request or write in it. **[docs: docs.flathub.org/docs/for-app-authors/requirements, "Generative AI policy", 2026-12-22]**
- A file on a GitHub release may have up to 2 GiB, with no limit on a release's size or on the bandwidth, and GitHub's docs name releases as the way to hand out large binaries. **[docs: docs.github.com, "About releases" and "About large files on GitHub", 2026-12-23]**
- A GitHub Pages site may have 1 GB, with a soft limit of 100 GB of traffic a month. Use far beyond others' may be throttled, there and on releases. **[docs: same, "GitHub Pages limits" and "Acceptable Use Policies", 9]**
- As a repository instead of one file, an app with Qt WebEngine took 301 MB, its largest file 88 MB. **[verified 2026-12-22, the trial's build, 193 MB as one file]**

## R_flatpak_localhost — Does a program in a Flatpak know `localhost`?

- Only if the computer's `/etc/hosts` has it, which the sandbox gets, or its DNS says it. The KDE runtime 6.11 asks `files myhostname resolve dns`, but has no `libnss_myhostname`, which answers for the name elsewhere. With neither, `getaddrinfo` fails with `Temporary failure in name resolution`, while `127.0.0.1` works. **[verified 2026-12-23, Flatpak 1.16.6]**
- systemd-resolved's stub answers for `localhost`, `::1` first. **[verified 2026-12-23, systemd of Ubuntu 26.04]**
- `ssh-keyscan` then ends with 1, as where nothing listens, and says the reason on stderr once for each kind of key; where nothing listens it says nothing. **[verified 2026-12-23, OpenSSH 10.2p1]**
- On Ubuntu, `ssh-keyscan` fails with the same words for every name, whatever `/etc/hosts` has: `R_apparmor_ssh_keyscan`.

## R_apparmor_ssh_keyscan — Why can't ssh-keyscan look up a name in a Flatpak on Ubuntu, where getent can?

- Ubuntu's `apparmor` has a profile for `/usr/bin/ssh-keyscan`, and its profiles for Flatpak's `bwrap` have `allow pix /**`: a program in the sandbox that has a profile of its own, by its path there, runs under that. `getent` and `ssh` have none. **[src, the packages of 26.04, 5.0.2, and of 26.10, 6.0.0~alpha1-0ubuntu4.1]**
- That profile allows `/etc/resolv.conf` and `/etc/hosts`, but Flatpak makes them links into `/run/host/monitor/`, which it doesn't, nor systemd-resolved's socket. glibc then knows no DNS server, and says `Temporary failure in name resolution`. The kernel's log has `apparmor="DENIED" operation="open" profile="ssh-keyscan" name="/run/host/monitor/resolv.conf"`, and the same for `hosts`. **[verified 2026-12-26, Ubuntu 26.04, kernel 7.0.0-48, Flatpak 1.16.6, freedesktop's runtime 25.08]**
- With those two files allowed in `/etc/apparmor.d/local/ssh-keyscan`, it finds names. **[verified 2026-12-26, same]**
- An address works, as does a copy of the program at another path; so does a name outside a sandbox. **[verified 2026-12-26, same computer, in a `bwrap` with `/etc` laid out as Flatpak does]**
- In Horda's Flatpak on 26.10, `getent` found a name and `ssh-keyscan` failed so, in the same sandbox. **[verified 2026-12-26, Ubuntu 26.10, kernel 7.3.0-15]**

## R_flatpak_getaddrinfo — Why does a Flatpak abort in `getaddrinfo` on Ubuntu 26.10?

- `Fatal glibc error: getaddrinfo.c:2534 (getaddrinfo): assertion failed: IN6_IS_ADDR_V4MAPPED (sin6->sin6_addr.s6_addr32)`, then SIGABRT, as Horda's Flatpak opens a code tab. The thread is Chromium's `ThreadPoolForeg`, in the app's own process, so all of Horda ends and not the page alone. **[verified 2026-12-25, Ubuntu 26.10, kernel 7.3.0-23]**
- In the same second, the kernel's log has `apparmor="DENIED" operation="connect"` for that process and thread, with `sock_type="dgram"`, under the profiles `bwrap` and `unpriv_bwrap`. The addresses are a CDN's: the name looked up is one on the internet, not the VM's code-server. Which one is **[unverified]**. **[verified 2026-12-25, same]**
- To sort a name's addresses, glibc connects one UDP socket to each in turn, and between them undoes that with `connect(AF_UNSPEC)`, whose error it ignores. Refused, the socket keeps its IPv6 address, and the next IPv4 address fails the assertion. So it takes a name with both kinds, and a computer with IPv6. **[docs: Launchpad 2193725 and 2193671]**
- The kernel's fix for CVE-2026-139110, "apparmor: mediate AF_UNSPEC socket disconnects", refuses it also where the profile allows all of the network. Reported there: 7.3.0-15 works, 7.3.0-23 and 7.3.0-24 don't, nor does 7.0.0-57, proposed for 26.04; snaps are hit as well. No fix yet on 2026-12-25. **[docs: same]**
- Reported to help: the older kernel, or no IPv6 on the connection. The two `bwrap` profiles in complain mode help too, but then AppArmor confines no Flatpak's `bwrap`. **[docs: Launchpad 2193725]**

## R_fzf_filter — Can fzf search without its screen?

- `fzf --filter=<typed>` reads the lines, prints the matches, best first, and exits with 1 if there are none. **[verified 2026-12-13, fzf 0.75.0]**
- 200,000 folders, 6 MB, take 0.06 to 0.07 seconds. **[verified 2026-12-13, same]**
- `--nth=2..` with `--delimiter` keeps the first field out of the search and still prints it. **[verified 2026-12-13, same]**
- The matches come by score, and among equal scores by `--tiebreak`: length, chunk, pathname, begin, end or the input's order. Nothing gives a line a weight of its own. **[docs, `fzf --help`, fzf 0.75.0]**
- With `--scheme=path`, two lines that tie on all of that come in the input's order: `work/shelf` and `work/shell` come as given, for `sh`, and `work/shop` before both, as it is shorter. **[verified 2026-12-14, fzf 0.75.0 and 0.67.0]**
- Alt+C walks the folders itself, with `--walker=dir,follow,hidden`: through links, hidden ones too, and without `.git` and `node_modules`. **[src, fzf 0.75.0, shell/key-bindings.bash and `fzf --help`]**

## R_find_links — What does `find -L` do with links?

- It follows links to folders, also out of where it started, and `-type d` is true for them; a link to a file, or to nothing, is no folder. **[verified 2026-12-14, findutils 4.11.0]**
- A link to a folder above it is a loop: it says `File system loop detected` on stderr, leaves the link out, lists the rest and ends with 1. **[verified 2026-12-14, same]**
- `-fstype` is that of where a link leads, so `-fstype proc -o -fstype sysfs` with `-prune` keeps it out of `/proc` and `/sys`. A link to `/` lists the rest of the system. **[verified 2026-12-14, same]**
- `-samefile /` is true for a link that leads to `/`, so with `-prune` it keeps out of the rest of the system. **[verified 2026-12-25, findutils 4.11.0]**
- A link to `/` comes without anybody making it: flatpak-builder's app folder has `var/run`, a link to `/run`, and Fedora's `toolbox.conf` of tmpfiles.d makes `/run/host` a link to `../`. A home with one such build listed more than 100 MB in 21 seconds; without what is behind `/`, 270 KB in 0.2. **[verified 2026-12-25, same, Fedora 45]**

## R_find_prune — Can find stop at a folder that holds a given file?

- Its tests look at the file it is at; the one that looks into a folder is `-empty`. `-prune` keeps it out of the folder it is at, so whether to go in has to be known from the folder alone. **[docs, find(1), findutils 4.10.0]**
- So stopping at a folder that holds a `pom.xml` takes `-exec test -e {}/pom.xml \;` at every folder, a process each. **[docs, same]**
- In a home of 33,122 folders, 79 of them the outermost to hold `.git` or a build tool's file, listing every folder takes 0.35 seconds, and printing those files too 0.46. Testing each folder and stopping at those 79 walks 1,055 folders in 1.5 seconds. **[verified 2026-12-14, findutils 4.10.0, warm cache]**
- The time is the processes': with `-exec test -e '{}/.git' \;`, 1,000 folders without `.git` take 0.8 seconds, 10,000 take 8, where listing them alone takes 0.01 and 0.06. In a home of 3,481 folders and marks, nearly all inside repositories, stopping takes 0.1 seconds rather than 0.3, and prints 1.7 KB rather than 253. **[verified 2026-12-25, findutils 4.11.0, warm cache]**

## R_vscode_remote_ssh — What runs where with VS Code's Remote - SSH, and what may the remote do?

- It installs the VS Code Server on the remote machine, and most extensions run there; the window, and the extensions that change it such as themes, run on the client machine. **[docs, code.visualstudio.com/docs/remote/ssh, 2026-12-14]**
- Microsoft's own security note: "A compromised remote could use the VS Code Remote connection to execute code on your local machine." It says to connect only to machines you trust. **[docs, the extension's Marketplace page, 2026-12-14]**
- The Remote Development extensions and the VS Code Server are not open source, and the server is "not intended or licensed for use by other clients". **[docs, code.visualstudio.com/docs/remote/faq, 2026-12-14]**

## R_orca — What does Orca do with a remote machine?

- It is a desktop app on Electron, for macOS, Windows and Linux. **[docs, orca.dev/docs/install; src: `electron.vite.config.ts`, 2026-12-14]**
- Over ssh, it installs a server of its own on the machine at the first connection, and keeps it up to date. The terminals live in that server, so they outlive the app and a lost connection, and Orca attaches to them again. **[docs, orca.dev/docs/ssh, 2026-12-14]**
- It connects with an ssh client of its own; the system's `ssh` is the fallback. **[docs, same]**
- By default it accepts a host's key the first time, shows its fingerprint and remembers it; it refuses a key that changed, and follows `StrictHostKeyChecking` from the user's config. **[docs, same]**
- It forwards the ports it sees listening on the machine. **[docs, same]**
- Besides terminals it has an editor (Monaco), a diff viewer, a chat with the agent, and a git worktree per agent. **[docs, orca.dev/docs and its README, 2026-12-14]**
- A worktree can start an environment of its own, a cloud sandbox, a VM or a Docker container, from a recipe in the repository, through the user's account at a provider. **[docs, orca.dev/docs/ways-to-run, 2026-12-14]**
- Its docs don't say what a taken-over machine could do to the client machine through Orca. **[docs, orca.dev/docs/ssh and orca.dev/docs/bots/security, 2026-12-14]**
- It releases about every day: v1.4.305 to v1.4.310 came out from 11 to 14 December 2026, and its README says "We ship daily". **[docs, its releases page, 2026-12-14]**

## R_orca_status — How does Orca tell whether an agent in a terminal works or waits?

- It installs hooks into each agent it knows, Claude Code's into a plugin of its own, and they post what happens to a server of Orca's on the client machine, with a port and a token from the pane's environment; on a remote machine it writes the hooks' scripts there over SFTP. **[src, github.com/stablyai/orca at e0c59e6: `src/main/agent-hooks/README.md`, `src/main/claude/hooks/claude-hook-plugin.ts`, `src/main/agent-hooks/installation/scripts/managed-script-write-remote.ts`, 2026-12-17]**
- For Claude Code it hooks SessionStart, UserPromptSubmit, Stop, StopFailure, SubagentStart, SubagentStop, TeammateIdle, PreToolUse, PostToolUse, PostToolUseFailure, PermissionRequest and PostCompact, and SessionEnd and Elicitation from the versions where they arrive reliably; a comment says that PreCompact can come on an abort, so taking it for work left a pane stuck. **[src, `src/main/claude/hooks/claude-managed-hook-events.ts`, same]**
- The hooks win; OSC 7501 (`R_program_status`) fills in where they are off, not installed, as on a fresh ssh host or for an agent started by hand, or silent for 2 minutes on a state the program has left. **[src, `src/main/agent-hooks/README.md`, same]**
- It also reads the agents' titles, by their glyphs: Claude Code's `✳` for idle, braille or a quarter circle for work. A comment says that Claude Code 2.1.228's change from braille to quarter circles once looked like the agent had ended (its issue 13889). **[src, `src/shared/agent-status/title/agent-title-glyphs.ts`, same]**

## R_orca_serve — How does Orca run as a server with its page in a browser, and how does a browser pair with it?

"src" is github.com/stablyai/orca at af87d6a; "verified" is v1.4.322, 2026-12-25: its `.deb` in a container and a VM of Ubuntu 26.04, its `.rpm` in a VM of Fedora 45 with SELinux enforcing, each from its cloud image; its page in Qt WebEngine 6.140.1 on Fedora 45, through ssh's `-L` to a port with another number.

- `orca-ide serve` runs Orca without its window: projects, terminals and agents live there, and desktops, phones and browsers are its clients. On Linux the command is `orca-ide`, as `orca` is GNOME's screen reader. Its docs call it beta. **[docs, `docs/site/content/docs/remote-servers.mdx` and `install.mdx`]**
- There is no install script: a `.deb`, an `.rpm`, an AppImage, and a server alone as a tarball, without a package repository. The `.deb` and the `.rpm` have the version in their names and don't update themselves. **[docs, same]**
- **The server alone, 72 MB, has no page for a browser;** that comes with the desktop app. **[docs, `remote-servers.mdx`]** Its program takes the page's folder as `--web-client-root`, which `orca-ide serve` doesn't pass on from the user. **[src, `src/main/orcad/serve-startup/orcad-command-arguments.ts`, `src/cli/runtime/serve/startup/serve-orcad-launch.ts`]**
- The `.deb` is 266 MB, the `.rpm` 231 MB; with what they depend on, GTK and Xvfb among it, a cloud image grows by 1.3 GB on Ubuntu and 1 GB on Fedora, in a minute and a half. Its service, idle, has 0.8 to 1.4 GB of memory by systemd's count: beside the server runs an Electron, for its browser panes. **[verified]**
- `dnf` takes the `.rpm` by its address and says that it "skipped OpenPGP checks". Neither package brings git, and without it the page says so. **[verified]**
- It listens on 6768 at **every** address unless given `--bind`; without `--port` it takes another port if 6768 is in use, with it, it fails. The port it has is in `~/.config/orca/orca-runtime.json`, beside a token. **[verified; docs, `orca-ide serve --help`]**
- `orca-ide serve service install --port 6768 --bind 127.0.0.1` writes the user's systemd unit `orca-serve.service`, which prints no link. It ends at logout unless `loginctl enable-linger`, which needs no password, over ssh either. With it, the service is there after a restart before anybody logs in. **[verified]**
- It takes 15 to 27 s from the start of the service until the server is ready. Until then there is no `orca-runtime.json` and `orca-ide pair` answers `runtime_unavailable`, as if there were no server, while `systemctl --user is-active orca-serve` says `active`. **[verified]**
- `orca-ide pair --address <host>:<port> --json` asks the running server for a link, in 0.4 s; if there is none, exit 1 and `runtime_unavailable`. `webClientUrl` is `http://<host>:<port>/web-index.html#pairing=…`. Only the server's own user can ask. **[verified; docs, `orca-ide pair --help`]**
- **The link holds the address that the page connects to,** a WebSocket at `--address`, whatever address the page itself came from. Through a forwarded port with another number, the server's own link shows Orca, which then can't connect; one made with `--address 127.0.0.1:<forwarded port>` works. **[verified]**
- The page takes the secret out of its address, makes a key pair that can't be exported, and is a device of its own from then on. Opened again without the link, it is still paired, also after the VM restarted. The key is under the page's address, so another port has to pair again. **[verified; src, `src/renderer/src/web/`]** The same in Horda's Flatpak, with Qt WebEngine 6.11.3 and Chromium 140. **[verified]** It needs Ed25519 in WebCrypto: in a browser without, the pairing ends with the page. **[src, `web-device-key.ts`]** Chromium has it by default from 137 on **[docs: blogs.igalia.com/jfernandez, 2025]**: Ubuntu 26.04's Qt WebEngine, Chromium 134, answers `generateKey` with NotSupportedError, and Fedora 45's, 140, makes the key. **[verified 2026-12-25]**
- Each link that is used leaves a device in `orca-ide pair devices`, beside the browser's; a browser that paired again was in the list a second time in one try, and not in another; `orca-ide pair revoke <id>` ends one. A link that wasn't used is given again. **[verified]**
- Its connection cut for 20 s, the page stays as it is, and connects again by itself. **[verified]**
- The page asks Qt for no permission as it loads. It has no downloads and no vault for passwords. **[verified; docs, `editing/file-explorer.mdx`, `browser/overview.mdx`]** Its keys include Ctrl+N, Ctrl+T and Ctrl+W, a browser's own; in Qt WebEngine Ctrl+T reaches it, and its terminal takes what is typed. **[src, `src/shared/keybindings/`; Ctrl+T and the typing verified]**
- Updated from 1.4.321 to 1.4.322 with the service stopped, the newer `.deb` installed and the service started, it keeps its projects and the paired devices. **[verified]**
- `orca-ide repo add --path ~/shop` gives it a project, and the page shows it. No address of the page's that opens a project was found. **[verified; src, `src/renderer/src/web/pairing/web-pairing.ts`]**
- It makes worktrees in `~/orca/workspaces/<project>/<name>`. **[verified]**
- Signed in to Orca Cloud, `orca-ide auth login`, a server can be reached by phones through Orca's relay. Until then it isn't. **[docs, `remote-servers.mdx`; verified: its log says "relay offline"]**

## R_devpod — What does DevPod do with a remote machine?

- It is a desktop app on Tauri, for macOS, Windows and Linux. **[docs, github.com/loft-sh/devpod, 2026-12-14]**
- It needs no server of its own. It makes a dev container on the client machine's Docker, on a machine over ssh or in Kubernetes, or creates a cloud VM for it, and calls itself "the glue that connects your local IDE to a machine". **[docs, same, and devpod.sh/docs/managing-providers/what-are-providers]**
- It opens VS Code or a JetBrains IDE on the client machine; any other connects over ssh. **[docs, devpod.sh/docs/what-is-devpod, 2026-12-14]**
- That VS Code reaches the container through Remote - SSH: **[unverified]**

## R_coder_desktop — What does Coder Desktop need?

- It runs on macOS and Windows; its docs name no Linux version. **[docs, coder.com/docs/user-guides/desktop, 2026-12-14]**
- It needs a Coder deployment, v2.20.0 or later, and reaches its workspaces through a VPN tunnel, each as `<name>.coder`. **[docs, same]**
- A workspace opens in VS Code or Cursor on the client machine through Coder's extension, in a JetBrains IDE through Toolbox or Gateway, in any IDE over ssh, or in code-server in the browser. **[docs, coder.com/docs/user-guides/workspace-access, 2026-12-14]**

## R_vmforai — What does vmforai do with libvirt VMs?

- It is "a single Bash script with no dependencies beyond OpenSSH (and virsh for libvirt VMs, Python for the UI)"; the UI is a terminal one, in Textual, that shows the shells and agents of the VMs. It was called vmagents until 0.24. **[docs, github.com/emincan2000/vmforai, 2026-12-14]**
- It creates, starts, stops and snapshots libvirt VMs, with `virsh` and `virt-install`, and `undo` goes back to a snapshot. **[docs, same]**
- It reaches any other machine over ssh with `--host`, but neither starts nor stops it. The only libvirt URI its README names is the local `qemu:///system`. **[docs, same]**
- An agent runs in tmux in the VM, and is there again once the connection is back. **[docs, same]**
- A project goes into the VM as a copy, a git bundle, and comes back as a branch; the VM gets no ssh keys and no GitHub token. **[docs, same]**
- `net restricted` limits the VM's network through a libvirt network filter and a proxy on the computer, which the VM can't change. **[docs, same]**
- It keeps the hosts' keys in a `known_hosts` of its own and refuses a key that changed until `vmforai forget`. **[docs, same]**
- It has no editor; `vmforai mount` shows a VM's folder on the computer through sshfs. **[docs, same]**
- Its README doesn't say what a taken-over VM could do to the computer. **[docs, same]**

## R_sadbox — How does sadbox keep an agent away from the computer?

- Each project gets a microVM on the computer sadbox runs on: Cloud Hypervisor on KVM on Linux, Apple's `container` on Apple silicon. **[docs, sadbox.iamsaravana.com, 2026-12-14]**
- The VM has no network card. It reaches out only through a proxy in sadbox's supervisor, which blocks every host until the user allows it, and logs the requests. **[docs, same]**
- Secrets stay with the supervisor; the VM gets placeholders, which the proxy swaps for them on the way to the hosts they belong to. **[docs, same]**
- The supervisor serves a dashboard to the browser at `localhost:7070`: a terminal (xterm.js), and an editor of its own with a git file tree, not VS Code. **[docs, same]**
- Agents run in tmux in the VM, and go on when the browser tab is closed. **[docs, same]**
- It starts, stops, restarts and rebuilds the VMs, and changes their memory and CPUs. **[docs, same]**
- Linux x86_64 is tested in CI, on Ubuntu 24.04; the site said not yet by hand. **[docs, github.com/sgsaravana/sadbox and its site, 2026-12-14]**
- It says the sandbox "limits some risk; it does not remove it". **[docs, its site, 2026-12-14]**

## R_agentmux — What does AgentMux do on a remote host?

- It is a desktop app in Go, on Wails 3 and React, for macOS, Windows and Linux; a server build serves the same UI to a browser. **[docs, github.com/tan-zhuo/AgentMux and its author's post of 2026-08-16, read 2026-12-14]**
- It reaches hosts over ssh, through jump hosts too, and works on the client machine as well.
  **[docs, same]**
- Each agent runs in tmux on its host, so it outlives the app, a sleep and a lost connection. **[docs, same]**
- Its editor is Monaco, over SFTP, where VS Code's extensions don't run; its author suggests code-server on the host, kept alive in tmux, for those. **[docs, the post]**
- It starts no VMs and claims no sandbox: an agent runs as the user on its host. It pins the hosts' ssh keys, and keeps credentials encrypted with a key in the OS's keychain. **[docs, its README, 2026-12-14]**

## R_agent_session_manager — What does agent-session-manager-desktop do?

- It is a desktop app in Go, on Wails 2, Svelte and xterm.js, for Linux, macOS and Windows. **[docs, github.com/izll/agent-session-manager-desktop, 2026-12-14]**
- A session is a tmux session, on the client machine or on a server over ssh, where it installs a helper of its own, `asmgrd`, at the first connection. **[docs, same]**
- A session has tabs, agents and shells, each a tmux window with a folder of its own; sessions outlive the app. **[docs, same]**
- Its editor is CodeMirror 6, beside a file browser. **[docs, same]**
- It starts no VMs; agents run as the user, on the client machine or on the server. It refuses a server whose ssh key changed. **[docs, same]**

## R_herdr — How does Herdr tell whether an agent in a pane works or waits?

- It is a terminal multiplexer of its own, in Rust, in place of tmux, "the runtime your coding agents live on". **[docs, github.com/herdrdev/herdr, its README, 2026-12-17]**
- It knows which of 24 agents runs in a pane by the processes of the pane's foreground process group, their names and their arguments. **[src, github.com/herdrdev/herdr at fc0f99a: `src/detect/mod.rs`, 2026-12-17]**
- For 22 of them it matches the last lines of the screen, the title and OSC 9;4's progress against rules of their own, regular expressions in a versioned TOML file for each agent. Claude Code's file has 17 rules, such as `do you want to proceed?` above numbered `Yes` and `No` lines for waiting on a permission, `esc to interrupt` for work, `❯` in the prompt's box for idle, and a braille or half-circle glyph at the title's start for work. **[src, `src/detect/manifests/claude.toml`, version 2026.10.11.1]**
- It holds a change from work to idle for up to 0.7 s, until three looks 100 ms apart agree, so that a flicker of the screen reads as nothing. **[src, `src/pane/agent_detection.rs`]**
- Hooks decide the state for pi, oh-my-pi, Mastra Code, OpenCode, Kilo Code and Kimi Code. Its hooks for Claude Code report only the session's id, for resuming it, and Claude Code's state comes from the screen. **[src, `src/detect/mod.rs` and `src/integration/assets/claude/herdr-agent-state.sh`]**
- Its changelog: hooks for Claude Code once reported state, until a subagent's end or a delayed event made an idle pane look busy, and a cancel left one busy; 0.6.7 (2026-06-03) cut Claude Code's, Codex's, Copilot's and others' hooks to the session's id, as Copilot's "do not provide complete lifecycle coverage". 0.9.5 (2026-10-14) dropped Codex's turn hooks once more. **[docs, its CHANGELOG.md]**
- It reads OSC 7501 (`R_program_status`) as well, and answers its probe. **[src, `src/pane/osc.rs` and `src/pane/terminal.rs`]**

## R_herdr_core — How does herdr-core keep a terminal, and what does it tell of it?

- `hc`, a server for each user, listens on a Unix socket and on no TCP port. A client elsewhere runs `herdr-core connect` over ssh and speaks JSON-RPC over stdin and stdout, a message a line, or framed after `hello`. **[docs, github.com/herdrdev/herdr-core at b7a5ad1, `docs/security.md`, `schema/README.md`; verified 2026-12-26, hc 0.1.23, Fedora 45, over a plain ssh]**
- It runs as services of the user's systemd, so all its terminals end some 10 s after the user's last login does, unless `loginctl enable-linger` is on; with it they go on. tmux 3.8, started over ssh, goes on without. **[verified 2026-12-26, both, 40 s after the last logout]** `hc` warns of it, and `server status` has `keeps_running_after_logout`, but that said false for a core that ran since before lingering was turned on, though its terminals lived. **[verified 2026-12-26]**
- `events.subscribe` gives every terminal at once, then each change: made and ended, title, labels, size, the program in front with its folder, and its OSC 7501 status, with `kind` and `msg` (`R_program_status`). It answers a program's probe for OSC 7501. **[verified 2026-12-26, a script that asks and reports as Claude Code does; not Claude Code itself]**
- `hc attach` draws on the normal screen, never the alternate one of its own, and passes title, OSC 7501 and OSC 8 on, the title and the status also at the attach. `--history N` prints the last N lines first, so that they scroll into the terminal's own history: of 500 lines all came. **[verified 2026-12-26]**
- A bell reaches only a client that is attached. One rung before is in no event and no field, and doesn't ring at the attach. **[verified 2026-12-26; src, no word of a bell in it]**
- A terminal has the size of the viewer that came or typed last: a laptop's of 120 by 40 was 60 by 24 while a phone's was attached, and 120 by 40 again once that left. **[verified 2026-12-26]**
- After a restart of the machine, a terminal made with `--keep` is there again with a new shell; all others are listed as finished, `stopped_by_restart`. **[verified 2026-12-26]**
- Ctrl+\ detaches `hc attach`; `detach_key` in the VM's config changes that. **[verified 2026-12-26; src, `config.rs`]**
- `hc run -- env NAME=value program` gives the program a variable: in `/proc/<pid>/environ` of the program alone, not of `hc`'s own processes. The list has a terminal's labels, whose value may be 400 characters of base64, but not in `hc ls --json`, which leaves them out: `hc get`, and `terminal.list` sent to `hc connect` as a line of JSON, have the whole record. **[verified 2026-12-26, hc 0.1.23, Fedora 45]**
- `hc ls`, and `hc server status` too, start a core where none runs. **[verified 2026-12-26, same]**
- `hc attach` ends with 0 when the program ended, whatever its exit code, and when it was detached; with 3 for a terminal that it doesn't know, 11 for a finished one. `hc get` then says which: `state`, `reason` and `exit_code`, and `hc read` still has what a finished one printed. **[verified 2026-12-26, same]** Also with 0 when it lost the core. **[src, v0.1.23, `attach.rs`, `cli.rs`]**
- `detach_key` is one of Ctrl with a letter or `@[\]^_`, and can't be none; `hc attach` looks for its byte in all that is typed, a paste too. It reads the config of its own `XDG_CONFIG_HOME`: with a folder there that has `detach_key = "ctrl+^"`, for that attach alone, Ctrl+\ reached the program as SIGQUIT and Ctrl+^ detached. **[verified 2026-12-26, same; src, `config.rs`, `attach.rs`]** The user's `socket` in the config then goes unread too, and `HC_SOCKET` has to say it. **[src, `paths.rs`]**
- With an `XDG_RUNTIME_DIR` other than `/run/user/<uid>`, it uses no systemd: the core is an ordinary process, its state below `XDG_STATE_HOME`. As root in a Fedora container without systemd, two such cores ran side by side, each with its own `t1`, and `hc server stop` left no process. **[verified 2026-12-26, hc 0.1.23, Fedora 45 container; src, `platform/systemd.rs` `manager`]**
- A paint starts with CAN and `CSI ? 47 l CSI H CSI 2 J`; the history follows, then as many line feeds as the screen has lines, `CSI H CSI 2 J` and the screen. A core keeps 5 MB of history a terminal (`history_mb`), some 2,900 lines at 200 columns, 270 kB in a paint, which came within 0.02 s in the VM. **[verified 2026-12-26, same; src, `ghostty-vt/src/lib.rs` `paint`]**
- It forgets a program's status once the shell that is the terminal's own program is in front again, and tells its events so, but not the terminal that is attached. **[verified 2026-12-26, hc 0.1.23; src, `foreground.rs`]**
- Herdr Mobile's bugs, all open on 2026-12-26: on Android a machine shows as offline though the core answered (herdr#6514, whose reporter's sshd has a forced command); iOS refuses a second user at an address it has (herdr-app#886; a maintainer on 2026-11-12: "it'll be in the next update"); it doesn't show the terminals of joined machines (herdr-app#1702, where somebody has a container on Android at a second sshd's port); and it is closed source (herdr-app#1223). Hirte, for the iPhone, is Apache-2.0. **[docs, GitHub's issues; none tried with a phone]**
- Herdr Mobile on an iPhone sends one command alone, a `sh -c` that finds `herdr-core` on the PATH or in `~/.local/bin` and runs its `connect`, and keeps that connection. It resizes a terminal that it opens, and labels it `herdr.seen`. It came back by itself after a minute locked, and after a change from Wi-Fi to cellular. It has no notifications yet: its settings say "soon". **[verified 2026-12-27, an iPhone, hc 0.1.23, through the Gateway to one VM]**
- Its Spaces are those of herdr-app's layout, the core's document `herdr-app`. While there is none, it shows a space for each folder that terminals are in. The first "New space" writes the document, and from then on every terminal that isn't in it is gone from Spaces, though it runs, and is still in the Inbox when it needs the user. Spaces written into the document by another client are there at once. A space whose last terminal is ended is gone from it. **[verified 2026-12-27, same; the document read before and after]**
- `hc machine add --via 'ssh horda@tower run <uuid>'` joins a VM's core through the Gateway as it is: the terminals of two VMs were in one `hc ls`, with their statuses, as `web/t1`, and a VM that went off and on was there again by itself. **[verified 2026-12-26, hc 0.1.23 as a user of its own on the host, horda-gateway of that day]**
- A release is a tar with one program of 8.6 MB, and its SHA-256 is on the same server, unsigned. **[verified 2026-12-26; docs, `docs/security.md`]**
