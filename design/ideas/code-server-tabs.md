# A project opens as a code-server tab

The next step. Enter in the project list opens the project; `R_webkit_code_server` has what is known
to work.

1. **Start the VM** if it is off, through `virsh`. It runs on the host, or over ssh on the machine that
   has the VMs, so the config needs to say where.
2. **Connect once per VM** and forward a local port to its code-server, which then needs to listen on
   `127.0.0.1` only.
3. **Show it:** a WebKit view on `?folder=<path>`, with a `NetworkSession` of its own per VM, so logins
   don't mix.

- **Keys:** Alt+1 to Alt+9 and Alt+arrows, taken in the capture phase. A colour per VM on its tabs.
- **Recent projects first** in the list.
- **A web app's page** goes to the normal browser, which has the developer tools.
- **Safety:** a page gets no way to call Horda, and only `http` and `https` links leave the tab.
- **If WebKit turns out slow:** Qt's web view is Chromium inside, and Fedora packages it.

## Open questions

- `Q_login`: code-server's password, or none, once only the tunnel can reach it? Other users of the
  host could use the forwarded port.
- `Q_connection_lost`: What does a tab show after a suspend, and who reconnects?
