"""主窗口：侧边导航 + 顶部状态栏 + 九个页面"""
import os
import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core import logbook, monitor as monitor_mod, nvapi, nvml_api, settings
from ..core import fancontrol, hardware
from ..version import APP_BUILD, APP_NAME, APP_VERSION, VERSION_DISPLAY
from . import icons, theme
from .widgets import Badge, Icon, LiveDot, Toast, ValueAnim

NAV = [
    ("home", "首页", "home"),
    ("info", "显卡信息", "chip"),
    ("monitor", "性能监控", "chart"),
    ("driver", "驱动管理", "download"),
    ("tuning", "超频调节", "gauge"),
    ("fan", "风扇控制", "fan"),
    ("rgb", "灯光控制", "rgb"),
    ("games", "游戏管理", "gamepad"),
    ("tools", "系统工具", "tools"),
    ("settings", "设置中心", "settings"),
]


class NavButton(QAbstractButton):
    def __init__(self, key, text, icon_name, parent=None):
        super().__init__(parent)
        self.key = key
        self.text = text
        self.icon_name = icon_name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(42)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())
        self._hover = False
        self._glow = 0.0
        self._anim = ValueAnim(self._apply_glow, 220, self)
        self.toggled.connect(self._on_toggle)

    def _apply_glow(self, v):
        self._glow = v
        self.update()

    def _on_toggle(self, on):
        self._anim.to(1.0 if on else 0.0)

    def setChecked(self, on):                    # noqa: N802 (Qt 命名)
        super().setChecked(on)
        if hasattr(self, "_anim"):
            self._anim.set_now(1.0 if on else 0.0)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def sizeHint(self):
        return QSize(190, 42)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 2, -8, -2)
        g = self._glow
        if g > 0.01:
            grad = QLinearGradient(r.topLeft(), r.topRight())
            c1 = QColor(theme.ACCENT)
            c1.setAlpha(int(38 * g))
            c2 = QColor(theme.VIOLET)
            c2.setAlpha(int(14 * g))
            grad.setColorAt(0, c1)
            grad.setColorAt(1, c2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(r, 10, 10)
            # 左侧高亮条
            bar = QRectF(r.left(), r.top() + 10, 3, r.height() - 20)
            bc = QColor(theme.ACCENT)
            bc.setAlpha(int(255 * g))
            p.setBrush(bc)
            p.drawRoundedRect(bar, 1.5, 1.5)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.NAV_HOVER))
            p.drawRoundedRect(r, 10, 10)

        color = theme.TEXT if g > 0.5 else (theme.TEXT if self._hover else theme.TEXT_DIM)
        icons.draw_icon(p, self.icon_name, QRectF(r.left() + 16, r.center().y() - 9, 18, 18),
                        theme.ACCENT if g > 0.5 else color)
        p.setFont(QFont("Microsoft YaHei UI", 10,
                        QFont.Weight.DemiBold if g > 0.5 else QFont.Weight.Normal))
        p.setPen(QColor(theme.NAV_ACTIVE_TEXT) if g > 0.5 else QColor(color))
        p.drawText(QRectF(r.left() + 44, r.top(), r.width() - 50, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text)
        p.end()


class Sidebar(QFrame):
    navigate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(212)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 0, 14)
        lay.setSpacing(0)

        # Logo
        head = QHBoxLayout()
        head.setContentsMargins(20, 0, 16, 0)
        head.setSpacing(10)
        self.logo = Icon("logo", 26, theme.ACCENT)
        head.addWidget(self.logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        t1 = QLabel("GALAX")
        f = QFont("Consolas", 14)
        f.setWeight(QFont.Weight.Bold)
        t1.setFont(f)
        t1.setStyleSheet(f"color:{theme.TEXT}; letter-spacing:2px;")
        t2 = QLabel("GPU MASTER")
        t2.setStyleSheet(f"color:{theme.MUTED}; font-size:9px; letter-spacing:2px;")
        col.addWidget(t1)
        col.addWidget(t2)
        head.addLayout(col)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addSpacing(22)

        self.buttons = {}
        for key, text, icon_name in NAV:
            b = NavButton(key, text, icon_name)
            b.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            lay.addWidget(b)
            self.buttons[key] = b
        lay.addStretch(1)

        # 底部状态
        foot = QFrame()
        foot.setStyleSheet(f"background:{theme.BG_SOFT}; border:1px solid {theme.BORDER_SOFT}; border-radius:12px;")
        fl = QVBoxLayout(foot)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.live = LiveDot(theme.OK, 7)
        row.addWidget(self.live)
        self.status = QLabel("监控运行中")
        self.status.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11px;")
        row.addWidget(self.status)
        row.addStretch(1)
        fl.addLayout(row)
        self.ver = QLabel(f"V{APP_VERSION} · Build {APP_BUILD.split('.')[-1]}")
        self.ver.setStyleSheet(f"color:{theme.MUTED}; font-size:10px;")
        fl.addWidget(self.ver)
        wrap = QVBoxLayout()
        wrap.setContentsMargins(12, 0, 12, 0)
        wrap.addWidget(foot)
        lay.addLayout(wrap)

    def set_active(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)

    def set_status(self, text, color=theme.OK, live=True):
        self.status.setText(text)
        self.live.setVisible(live)
        self.live.set_color(color)


class Header(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(62)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 22, 0)
        lay.setSpacing(12)
        self.title = QLabel("首页")
        self.title.setStyleSheet(f"color:{theme.TEXT}; font-size:15px; font-weight:600;")
        lay.addWidget(self.title)
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        lay.addWidget(self.sub)
        lay.addStretch(1)

        self.admin_badge = Badge("标准权限", "idle")
        lay.addWidget(self.admin_badge)

        self.chip_pill = QLabel("")
        self.chip_pill.setStyleSheet(
            f"color:{theme.TEXT_DIM}; background:{theme.CARD_HI}; border:1px solid {theme.BORDER};"
            "border-radius:11px; padding:4px 10px; font-size:11px;")
        lay.addWidget(self.chip_pill)

        self.temp_pill = QLabel("-- °C")
        self.temp_pill.setStyleSheet(
            f"color:{theme.OK}; background:rgba(47,217,138,0.10);"
            "border:1px solid rgba(47,217,138,0.28); border-radius:11px;"
            "padding:4px 10px; font-size:11px; font-family:Consolas;")
        lay.addWidget(self.temp_pill)

        self.util_pill = QLabel("GPU -- %")
        self.util_pill.setStyleSheet(
            f"color:{theme.ACCENT}; background:rgba(37,208,240,0.09);"
            "border:1px solid rgba(37,208,240,0.25); border-radius:11px;"
            "padding:4px 10px; font-size:11px; font-family:Consolas;")
        lay.addWidget(self.util_pill)


class MainWindow(QMainWindow):
    """同时作为页面共享的应用上下文"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{VERSION_DISPLAY}  ·  影驰显卡驱动管理与性能监控")
        self.resize(1320, 860)
        self.setMinimumSize(1120, 720)
        self.cfg = settings.get_settings()
        self.identity = hardware.get_identity()
        self.monitor = monitor_mod.Monitor(self)
        self.fan = fancontrol.get_manager()
        self.last_sample = None
        self._pages = {}
        self._toasts = []
        self.current_key = "home"

        self._build_ui()

        self.monitor.sample.connect(self._on_sample)
        self.monitor.sample.connect(self.fan.on_sample)
        self.monitor.failed.connect(self._on_monitor_failed)
        self.monitor.recovered.connect(self._on_monitor_ok)

        self.goto("home")
        self._update_admin_badge()
        self.monitor.start()
        QTimer.singleShot(1800, self._apply_fan_autoload)
        theme.apply_dark_titlebar(self)

    def _build_ui(self):
        """构建（或重建）侧栏 + 顶栏 + 页面栈；切主题时整块重建即可刷新所有颜色。"""
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.goto)
        outer.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.header = Header()
        right.addWidget(self.header)
        self._stack_holder = QWidget()
        self.stack = QStackedWidget()
        holder_lay = QVBoxLayout(self._stack_holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        holder_lay.setSpacing(0)
        holder_lay.addWidget(self.stack)
        right.addWidget(self._stack_holder, 1)
        outer.addLayout(right, 1)

        from .pages import (driver_page, fan_page, games_page, gpuinfo_page, home_page,
                            monitor_page, rgb_page, settings_page, tools_page, tuning_page)
        self._page_classes = {
            "home": home_page.HomePage,
            "info": gpuinfo_page.InfoPage,
            "monitor": monitor_page.MonitorPage,
            "driver": driver_page.DriverPage,
            "tuning": tuning_page.TuningPage,
            "fan": fan_page.FanPage,
            "rgb": rgb_page.RgbPage,
            "games": games_page.GamesPage,
            "tools": tools_page.ToolsPage,
            "settings": settings_page.SettingsPage,
        }
        self._pages = {}

    def paintEvent(self, event):
        """窗口底色：深/浅色纯色，猫猫主题在底色上叠一层低透明度壁纸。"""
        p = QPainter(self)
        theme.paint_window_bg(p, self.rect())

    def apply_appearance(self, setting=None, notify=True):
        """切换外观：system / dark / light。重建界面并立即生效（不重启程序）。"""
        if setting is None:
            setting = self.cfg.get("appearance", "system")
        self.cfg.set("appearance", setting)        # 先落盘，重建页面时能读到新值
        name = theme.resolve(setting)
        self.cfg.set("appearance_resolved", name)
        theme.apply(name)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.qss())
            pal = app.palette()
            pal.setColor(pal.ColorRole.Window, QColor(theme.BG))
            pal.setColor(pal.ColorRole.Base, QColor(theme.CARD))
            pal.setColor(pal.ColorRole.Text, QColor(theme.TEXT))
            pal.setColor(pal.ColorRole.WindowText, QColor(theme.TEXT))
            app.setPalette(pal)

        key = self.current_key
        old = self.centralWidget()
        self.setCentralWidget(QWidget())          # 先摘掉，避免旧控件继续响应
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        self._build_ui()
        self._update_admin_badge()
        self.goto(key)
        theme.apply_dark_titlebar(self)
        if notify:
            label = {"system": "跟随系统", "dark": "深色", "light": "浅色",
                     "gcmm": "甘城猫猫"}.get(setting, setting)
            self.toast(f"外观已切换：{label}（当前{'浅色' if theme.is_light() else '深色'}）", "ok")

    def _apply_fan_autoload(self):
        try:
            r = fancontrol.apply_saved_at_startup()
            if r and not r[0]:
                self.toast(f"风扇配置自动加载失败：{r[1]}", "warning", 3600)
        except Exception as e:
            logbook.log(f"风扇配置自动加载异常：{e}", "warning")

    # ---------------------------------------------------------------- 页面
    def page(self, key):
        if key not in self._pages:
            cls = self._page_classes.get(key)
            if cls is None:
                return None
            page = cls(self)
            self._pages[key] = page
            self.stack.addWidget(page)
        return self._pages[key]

    def goto(self, key):
        try:
            page = self.page(key)
        except Exception as e:
            # 页面构建失败绝不允许表现为“点了没反应”
            page = None
            logbook.log(f"页面构建失败 {key}：{e}", "error")
            logbook.event("ui", f"页面构建失败 {key}: {e}")
            self.toast(f"页面加载失败：{e}", "danger", 6000)
        if page is None:
            return
        self.current_key = key
        self.stack.setCurrentWidget(page)
        self.sidebar.set_active(key)
        title = dict((k, t) for k, t, _ in NAV).get(key, "")
        self.header.title.setText(title)
        self.header.sub.setText(getattr(page, "SUBTITLE", ""))
        if hasattr(page, "on_show"):
            try:
                page.on_show()
            except Exception as e:
                logbook.log(f"页面刷新失败 {key}：{e}", "error")
                self.toast(f"页面刷新失败：{e}", "warning", 4000)

    # ---------------------------------------------------------------- 数据
    def _on_sample(self, s):
        self.last_sample = s
        t = s.get("temp")
        if t is not None:
            color = theme.OK if t < 70 else theme.WARN if t < 83 else theme.DANGER
            self.header.temp_pill.setText(f"{t} °C")
            self.header.temp_pill.setStyleSheet(
                f"color:{color}; background:{_rgba(color, 0.10)};"
                f"border:1px solid {_rgba(color, 0.28)}; border-radius:11px;"
                "padding:4px 10px; font-size:11px; font-family:Consolas;")
        u = s.get("gpu_util")
        if u is not None:
            self.header.util_pill.setText(f"GPU {u} %")
        if not self.header.chip_pill.text():
            name = s.get("name") or ""
            self.header.chip_pill.setText(name.replace("NVIDIA ", ""))
        page = self.stack.currentWidget()
        if hasattr(page, "on_sample"):
            page.on_sample(s)

    def _on_monitor_failed(self, msg):
        self.sidebar.set_status("监控中断", theme.DANGER, live=False)
        self.toast(msg, "danger", 4000)
        page = self.stack.currentWidget()
        if hasattr(page, "on_monitor_failed"):
            page.on_monitor_failed(msg)

    def _on_monitor_ok(self):
        self.sidebar.set_status("监控运行中", theme.OK, live=True)
        page = self.stack.currentWidget()
        if hasattr(page, "on_monitor_ok"):
            page.on_monitor_ok()

    # ---------------------------------------------------------------- 工具
    def _update_admin_badge(self):
        from ..core.privilege import is_admin
        if is_admin():
            self.header.admin_badge.set_kind("ok", "管理员权限")
        else:
            self.header.admin_badge.set_kind("idle", "标准权限")

    def toast(self, text, kind="info", ms=2600):
        t = Toast(self, text, kind, ms)
        t.adjustSize()
        margin = 26
        y = self.height() - t.height() - margin - 10
        t.move(self.width() - t.width() - margin, y)
        t.show()
        QTimer.singleShot(ms + 60, t.deleteLater)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for t in self.findChildren(Toast):
            if t.isVisible():
                t.move(self.width() - t.width() - 26,
                       self.height() - t.height() - 36)

    def closeEvent(self, e):
        if self.cfg.get("close_to_tray", False) and getattr(self, "tray", None):
            e.ignore()
            self.hide()
            self.tray.notify_hidden()
            return
        self.monitor.stop()
        try:
            if self.fan.mode != "auto":
                self.fan.ctl.restore_auto()
                logbook.log("退出前恢复显卡原厂风扇控制", "fan")
        except Exception:
            pass
        nvml_api.get_nvml().shutdown()
        super().closeEvent(e)


def _rgba(hexcolor, a):
    c = QColor(hexcolor)
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"
