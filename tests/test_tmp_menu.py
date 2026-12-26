"""Throwaway: how often the window gets no keyboard back after the menu."""
import sys, time
import pytest
from PySide6.QtGui import QGuiApplication
from tests.desktop import wait_until
from tests.window import *
from tests.window import has_keys, menu, open_menu, new_terminal
from tests.test_window import *  # fixtures

@pytest.mark.parametrize("n", range(12))
def test_menu_back(boxes, open_window, desktop, code_server, n):
    vm = boxes.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    print(f"@@ {n} menu", file=sys.stderr, flush=True)
    open_menu(window, desktop)
    desktop.press("t")
    try:
        wait_until(lambda: len(tab_order(window)) == 3 and not menu(window) and has_keys(window), 6)
    except AssertionError:
        a = QGuiApplication.instance()
        print(f"@@ {n} LOST tabs={tab_order(window)} menu={menu(window)} focus={QGuiApplication.focusWindow()} active={window.isActiveWindow()} state={a.applicationState()} tops={[(w, w.isVisible()) for w in a.topLevelWindows()]}", file=sys.stderr, flush=True)
        raise
    print(f"@@ {n} ok", file=sys.stderr, flush=True)
