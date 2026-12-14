"""The window and what is in it. Picks the GTK versions before any module here imports them."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
gi.require_version("Vte", "3.91")
