"""开发期自检：逐页构建，捕获异常（不进入事件循环）"""
import os
import sys
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from PySide6.QtWidgets import QApplication   # noqa: E402

app = QApplication([])
from galax.ui.main_window import MainWindow    # noqa: E402

win = MainWindow()
pages = ["home", "info", "monitor", "driver", "tuning", "fan", "games", "tools", "settings"]
bad = 0
for key in pages:
    try:
        p = win.page(key)
        win.goto(key)
        app.processEvents()
        print(f"OK   {key}")
    except Exception:
        bad += 1
        print(f"FAIL {key}")
        traceback.print_exc()
print("bad =", bad)
win.monitor.stop()
sys.exit(1 if bad else 0)