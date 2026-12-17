# How quickly Chromium's security fixes reach Horda's pages

Horda draws code-server's pages with Qt WebEngine (D_qt_webengine), and a page is the VM's to
write: the page engine is where a VM's code runs on the host. Qt WebEngine's Chromium is older
than Chromium's own, 134 in Ubuntu 26.04 and 140 in Fedora 45 (R_qt_webengine), and gets the
security fixes that Qt brings back to it.

- `Q_updates`: how far it trails, and how long a fix takes to reach the host: from Chromium's
  release to Qt's patch release, then to Fedora's and Ubuntu's updates. Whether Ubuntu's Qt
  WebEngine is in `universe`, with no promise of security updates, as suspected, or in `main`.
  How WebKitGTK compared, to say whether the move cost the first promise anything.
- What Horda could do about it, if it trails far: say so in the window, as it does for a VM whose
  network isn't clean; or keep it to Fedora.

The answer goes into D_qt_webengine, whose last paragraph says it isn't known yet.
