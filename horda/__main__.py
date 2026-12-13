"""Starts the app: `bin/horda`, or `python3 -m horda` in the checkout."""

import sys
from pathlib import Path

from horda.ui.window import Window  # first: horda.ui picks the GTK versions

from gi.repository import Adw, GLib  # isort: skip


def main() -> None:
    app = Adw.Application(application_id="local.Horda")
    config_path = Path(GLib.get_user_config_dir()) / "horda" / "config.toml"

    def activate(app: Adw.Application) -> None:
        # A second start of Horda lands here too: show the window that is already open.
        (app.get_active_window() or Window(app, config_path)).present()

    app.connect("activate", activate)
    sys.exit(app.run([]))


if __name__ == "__main__":
    main()
