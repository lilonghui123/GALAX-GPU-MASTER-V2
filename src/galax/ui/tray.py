"""系统托盘：迷你监控与快捷入口"""
from PySide6.QtCore import QObject, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..core import logbook
from ..version import APP_NAME, APP_VERSION
from . import icons, theme


def app_icon(size=64):
    """优先使用随程序发布的图标文件，缺失时退回自绘图标"""
    import os
    import sys
    from ..core import settings as settings_mod
    roots = []
    if getattr(sys, "frozen", False):
        roots.append(os.path.dirname(sys.executable))
        roots.append(getattr(sys, "_MEIPASS", ""))
    else:
        roots.append(settings_mod.app_root())
        roots.append(os.path.join(settings_mod.app_root(), "app"))
    for root in roots:
        if not root:
            continue
        for name in ("galax_gpu_master.ico", "galax_gpu_master.png",
                     os.path.join("app", "galax_gpu_master.ico"),
                     os.path.join("app", "galax_gpu_master.png")):
            p = os.path.join(root, name)
            if os.path.exists(p):
                ic = QIcon(p)
                if not ic.isNull():
                    return ic
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    bg = QColor("#0B1220")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(0, 0, size, size, size * 0.22, size * 0.22)
    icons.draw_icon(p, "logo", QRectF(size * 0.16, size * 0.16, size * 0.68, size * 0.68),
                    theme.ACCENT)
    p.end()
    return QIcon(pm)


class Tray(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.icon = QSystemTrayIcon(app_icon(), win)
        self.icon.setToolTip(f"{APP_NAME} V{APP_VERSION}")
        self.menu = QMenu()
        self.act_show = QAction("打开主界面", self.menu)
        self.act_show.triggered.connect(self.restore)
        self.act_monitor = QAction("性能监控", self.menu)
        self.act_monitor.triggered.connect(lambda: self._goto("monitor"))
        self.act_tuning = QAction("超频调节", self.menu)
        self.act_tuning.triggered.connect(lambda: self._goto("tuning"))
        self.menu.addAction(self.act_show)
        self.menu.addSeparator()
        self.menu.addAction(self.act_monitor)
        self.menu.addAction(self.act_tuning)
        self.menu.addSeparator()
        self.act_quit = QAction("退出", self.menu)
        self.act_quit.triggered.connect(self._quit)
        self.menu.addAction(self.act_quit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.icon.show()
        win.monitor.sample.connect(self._on_sample)

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore()

    def _goto(self, key):
        self.restore()
        self.win.goto(key)

    def restore(self):
        self.win.showNormal()
        self.win.activateWindow()
        self.win.raise_()

    def notify_hidden(self):
        if not self.win.cfg.get("notify_events", True):
            return
        self.icon.showMessage(f"{APP_NAME} 仍在后台运行",
                              "显卡监控继续工作，点击托盘图标可恢复窗口。",
                              QSystemTrayIcon.MessageIcon.Information, 2500)

    def _on_sample(self, s):
        if not self.win.cfg.get("tray_show_metrics", True):
            return
        t = s.get("temp")
        u = s.get("gpu_util")
        p = s.get("power")
        self.icon.setToolTip(
            f"{APP_NAME} V{APP_VERSION}\n"
            f"GPU：{s.get('name', '--')}\n"
            f"温度 {t if t is not None else '--'} °C · 使用率 {u if u is not None else '--'} %\n"
            f"功耗 {p if p is not None else '--'} W · 核心 {s.get('clock_core', '--')} MHz")

    def _quit(self):
        self.win.cfg.set("close_to_tray", False)
        self.icon.hide()
        self.win.close()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def message(self, title, body):
        if self.win.cfg.get("notify_events", True):
            self.icon.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 3000)