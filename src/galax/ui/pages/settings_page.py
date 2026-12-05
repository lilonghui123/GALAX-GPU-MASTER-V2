"""设置中心：采样、界面、通知、日志、更新源与关于"""
import os
import sys

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QVBoxLayout, QWidget)

from ...core import logbook, settings, systools
from ...version import ABOUT_TEXT, APP_BUILD, APP_VERSION, VERSION_DISPLAY
from .. import theme, widgets
from ..worker import Worker
from .base import BasePage


class SettingsPage(BasePage):
    SUBTITLE = "采样频率、托盘行为、日志保留、更新源与软件信息"

    def build(self):
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._monitor_card(), 0, 0)
        grid.addWidget(self._ui_card(), 0, 1)
        grid.addWidget(self._update_card(), 1, 0)
        grid.addWidget(self._data_card(), 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.add(grid)
        self.add(self._about_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 监控
    def _monitor_card(self):
        card = widgets.Card("监控设置", "立即生效并写入配置文件", "chart")
        lab = QLabel("采样间隔")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(lab)
        self.seg_interval = widgets.SegmentedControl(["0.5 秒", "1 秒", "2 秒", "5 秒"])
        cur = int(self.cfg.get("poll_ms", 1000))
        self.seg_interval.set_current({500: "0.5 秒", 1000: "1 秒",
                                       2000: "2 秒", 5000: "5 秒"}.get(cur, "1 秒"))
        self.seg_interval.changed.connect(self._set_interval)
        card.add(self.seg_interval)

        lab2 = QLabel("历史曲线保留点数")
        lab2.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(lab2)
        self.slider_points = widgets.ValueSlider(60, 1800, int(self.cfg.get("history_points", 300)),
                                                 " 点", step=60)
        self.slider_points.valueChanged.connect(self._set_points)
        card.add(self.slider_points)

        note = QLabel("历史数据保存在内存中，退出程序后清空；需要长期留存请使用「性能监控 → 导出数据」。")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        card.add(note)
        card.body.addStretch(1)
        return card

    def _set_interval(self, label):
        ms = {"0.5 秒": 500, "1 秒": 1000, "2 秒": 2000, "5 秒": 5000}.get(label, 1000)
        self.monitor.set_interval(ms)
        self.toast(f"采样间隔已设为 {label}", "ok")

    def _set_points(self, v):
        self.cfg.set("history_points", int(v))
        self.monitor.points = int(v)
        for k in list(self.monitor.history.keys()):
            self.monitor.history[k].maxlen = int(v)

    # ---------------------------------------------------------------- 界面
    def _ui_card(self):
        card = widgets.Card("外观与托盘", "外观可跟随系统，窗口关闭/最小化行为", "settings")
        lab = QLabel("界面外观")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(lab)
        cur = self.cfg.get("appearance", "system") or "system"
        self.seg_appear = widgets.SegmentedControl(["跟随系统", "深色", "浅色", "甘城猫猫"])
        self.seg_appear.set_current({"system": "跟随系统", "dark": "深色", "light": "浅色",
                                     "gcmm": "甘城猫猫"}.get(cur, "跟随系统"))
        self.seg_appear.changed.connect(self._set_appearance)
        card.add(self.seg_appear)
        tip = QLabel("「甘城猫猫」为浅色主题，会叠加壁纸背景；其余为纯色界面。")
        tip.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        card.add(tip)
        self.switches = {}
        for key, label, hint in (
                ("minimize_to_tray", "最小化到系统托盘", "最小化时隐藏任务栏图标，只在托盘保留"),
                ("close_to_tray", "关闭窗口时最小化到托盘", "关闭按钮不退出程序，监控继续运行"),
                ("tray_show_metrics", "托盘提示显示实时指标", "鼠标悬停托盘图标时显示温度/使用率"),
                ("notify_events", "异常事件弹出通知", "温度过高、驱动异常时弹出系统通知")):
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 6, 0, 6)
            lay.setSpacing(10)
            sw = widgets.ToggleSwitch(bool(self.cfg.get(key)))
            sw.toggled.connect(lambda on, k=key: self._set_switch(k, on))
            lay.addWidget(sw)
            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(label)
            t.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
            h = QLabel(hint)
            h.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
            col.addWidget(t)
            col.addWidget(h)
            lay.addLayout(col, 1)
            card.add(row)
            self.switches[key] = sw

        card.body.addStretch(1)
        return card

    def _set_switch(self, key, on):
        self.cfg.set(key, bool(on))
        logbook.event("settings", f"{key} = {on}")
        self.toast("设置已保存", "ok", 1500)

    def _set_appearance(self, label):
        mode = {"跟随系统": "system", "深色": "dark", "浅色": "light",
                "甘城猫猫": "gcmm"}.get(label, "system")
        self.cfg.set("appearance", mode)
        # 切换会重建整个界面（含本页），延后一帧再执行，避免在自身回调里销毁自己
        win = self.win
        QTimer.singleShot(0, lambda: win.apply_appearance(mode))

    # ---------------------------------------------------------------- 更新
    def _update_card(self):
        card = widgets.Card("软件更新", "读取自定义清单（JSON），失败不会影响使用", "download")
        lab = QLabel("更新清单地址（返回 JSON：version / url / notes）")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(lab)
        self.edit_manifest = QLineEdit(self.cfg.get("update_manifest") or "")
        self.edit_manifest.setPlaceholderText("https://example.com/galax-gpu-master/latest.json")
        self.edit_manifest.setStyleSheet(f"""
            QLineEdit {{ background:{theme.FIELD_BG}; border:1px solid {theme.BORDER}; border-radius:9px;
                         padding:8px 10px; color:{theme.TEXT}; font-size:12px; }}
            QLineEdit:focus {{ border:1px solid {theme.ACCENT_DEEP}; }}
        """)
        card.add(self.edit_manifest)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("保存地址", "Ghost", "save")
        b1.clicked.connect(self._save_manifest)
        row.addWidget(b1)
        b2 = widgets.ActionButton("检查更新", "Primary", "refresh")
        b2.clicked.connect(self._check_update)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)

        self.upd_result = QLabel("")
        self.upd_result.setWordWrap(True)
        self.upd_result.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(self.upd_result)

        lab2 = QLabel("日志保留天数")
        lab2.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(lab2)
        self.slider_days = widgets.ValueSlider(7, 180, int(self.cfg.get("keep_days", 30)), " 天",
                                               step=1)
        self.slider_days.valueChanged.connect(
            lambda v: self.cfg.set("keep_days", int(v)))
        card.add(self.slider_days)
        card.body.addStretch(1)
        return card

    def _save_manifest(self):
        self.cfg.set("update_manifest", self.edit_manifest.text().strip())
        self.toast("更新源地址已保存", "ok")

    def _check_update(self):
        self.cfg.set("update_manifest", self.edit_manifest.text().strip())
        self.upd_result.setText("正在检查…")
        w = Worker(systools.check_self_update)
        w.done.connect(self._on_update)
        w.failed.connect(lambda m: self.upd_result.setText(f"检查失败：{m}"))
        self._worker = w
        w.start()

    def _on_update(self, res):
        data, msg = res
        self.upd_result.setText(msg)
        if data and data.get("url"):
            if QMessageBox.question(self, "发现新版本", f"{msg}\n是否打开下载页面？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                    ) == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(data["url"]))

    # ---------------------------------------------------------------- 数据
    def _data_card(self):
        card = widgets.Card("数据与维护", "配置文件、日志与备份的实际位置", "disk")
        for k, v in (("程序目录", settings.app_root()),
                     ("数据目录", settings.data_dir()),
                     ("日志目录", settings.logs_dir()),
                     ("备份目录", settings.backups_dir())):
            kv = widgets.KeyValueRow(k, v, mono=True)
            card.add(kv)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("打开数据目录", "Ghost", "folder")
        b1.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(settings.data_dir())))
        row.addWidget(b1)
        b2 = widgets.ActionButton("重置全部设置", "Danger", "refresh")
        b2.clicked.connect(self._reset_settings)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)

        mode = "便携模式（数据写在程序目录）" if settings.is_portable() else "安装模式（数据写在 %LOCALAPPDATA%）"
        lab = QLabel(f"当前运行模式：{mode}")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        card.add(lab)
        card.body.addStretch(1)
        return card

    def _reset_settings(self):
        if QMessageBox.question(self, "重置设置",
                                "将把本软件所有设置恢复为初始值（不影响显卡与驱动）。是否继续？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                ) != QMessageBox.StandardButton.Yes:
            return
        self.cfg.data = dict(settings.DEFAULTS)
        self.cfg.save()
        self.monitor.set_interval(1000)
        self.toast("设置已重置，部分选项需重启程序生效", "ok", 4000)

    # ---------------------------------------------------------------- 关于
    def _about_card(self):
        card = widgets.Card("关于", None, "logo")
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(widgets.Icon("logo", 34, theme.ACCENT))
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(VERSION_DISPLAY)
        f = t.font()
        f.setPointSize(14)
        f.setBold(True)
        t.setFont(f)
        t.setStyleSheet(f"color:{theme.TEXT};")
        col.addWidget(t)
        s = QLabel(f"版本 {APP_VERSION} · 构建 {APP_BUILD} · "
                   f"Python {sys.version.split()[0]} + PySide6 + NVML/NVAPI")
        s.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        col.addWidget(s)
        head.addLayout(col)
        head.addStretch(1)
        card.body.addLayout(head)

        body = QLabel(ABOUT_TEXT)
        body.setWordWrap(True)
        body.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px; line-height:150%;")
        card.add(body)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("NVIDIA 官方驱动", "Ghost", "download")
        b1.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://www.nvidia.cn/geforce/drivers/")))
        row.addWidget(b1)
        b2 = widgets.ActionButton("影驰官网", "Ghost", "shield")
        b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://www.szgalaxy.com/")))
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)
        return card
