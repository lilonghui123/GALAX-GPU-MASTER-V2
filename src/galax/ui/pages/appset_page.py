"""监控设置：采样间隔、保留天数、显示与分类规则、数据维护"""
import os
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QVBoxLayout, QWidget)

from ...core.appmon import classify
from ...core.appmon import history as history_mod
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

INTERVALS = [("0.5 秒（高精度）", 500), ("1 秒（推荐）", 1000), ("2 秒（省资源）", 2000),
             ("5 秒（低开销）", 5000)]
KEEP_DAYS = [("1 天", 1), ("3 天", 3), ("7 天", 7), ("14 天", 14), ("30 天", 30)]


class AppSetPage(BasePage):
    SUBTITLE = "监控中心自己的配置（appmon.json），不影响显卡与风扇设置"

    def build(self):
        cfg = self.win.amon.cfg

        # ---------------------------------------------------------- 采集
        self.card_run = widgets.Card("采集与记录", "采样越密曲线越细，开销也越高", icon="activity")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)

        grid.addWidget(self._k("总开关"), 0, 0)
        self.tg_enabled = widgets.ToggleSwitch(bool(cfg.get("enabled", True)))
        self.tg_enabled.toggled.connect(self._toggle_enabled)
        grid.addWidget(self.tg_enabled, 0, 1)

        grid.addWidget(self._k("采样间隔"), 1, 0)
        self.cb_interval = QComboBox()
        for text, ms in INTERVALS:
            self.cb_interval.addItem(text, ms)
        cur = int(cfg.get("interval_ms", 1000))
        idx = min(range(len(INTERVALS)), key=lambda i: abs(INTERVALS[i][1] - cur))
        self.cb_interval.setCurrentIndex(idx)
        self.cb_interval.setFixedWidth(210)
        self.cb_interval.currentIndexChanged.connect(self._save_interval)
        grid.addWidget(self.cb_interval, 1, 1)

        grid.addWidget(self._k("历史保留"), 2, 0)
        self.cb_keep = QComboBox()
        for text, d in KEEP_DAYS:
            self.cb_keep.addItem(text, d)
        keep = int(cfg.get("keep_days", 7))
        self.cb_keep.setCurrentIndex(min(range(len(KEEP_DAYS)),
                                         key=lambda i: abs(KEEP_DAYS[i][1] - keep)))
        self.cb_keep.setFixedWidth(210)
        self.cb_keep.currentIndexChanged.connect(self._save_keep)
        grid.addWidget(self.cb_keep, 2, 1)

        grid.addWidget(self._k("按应用聚合"), 3, 0)
        self.tg_group = widgets.ToggleSwitch(bool(cfg.get("group_by_app", True)))
        self.tg_group.toggled.connect(lambda on: self._set("group_by_app", bool(on)))
        grid.addWidget(self.tg_group, 3, 1)
        grid.addWidget(C.hint("关闭后，同名多个进程仍合并显示；逐进程数据可在「进程管理」查看。"), 3, 2)

        grid.addWidget(self._k("隐藏系统程序"), 4, 0)
        self.tg_hide = widgets.ToggleSwitch(bool(cfg.get("hide_system", False)))
        self.tg_hide.toggled.connect(self._toggle_hide)
        grid.addWidget(self.tg_hide, 4, 1)
        grid.addWidget(C.hint("开启后实时监控列表不再显示「系统程序」分类，减少干扰。"), 4, 2)

        grid.addWidget(self._k("自动分类"), 5, 0)
        self.tg_auto = widgets.ToggleSwitch(bool(cfg.get("auto_category", True)))
        self.tg_auto.toggled.connect(self._toggle_auto)
        grid.addWidget(self.tg_auto, 5, 1)
        grid.addWidget(C.hint("关闭后所有应用归入「其他应用」，仅你手动指定的规则生效。"), 5, 2)

        grid.addWidget(self._k("报警弹窗"), 6, 0)
        self.tg_notify = widgets.ToggleSwitch(bool(cfg.get("notify_tray", True)))
        self.tg_notify.toggled.connect(lambda on: self._set("notify_tray", bool(on)))
        grid.addWidget(self.tg_notify, 6, 1)
        self.btn_alerts = widgets.ActionButton("去设置阈值", "Link")
        self.btn_alerts.clicked.connect(lambda: self.win.goto("appalerts"))
        grid.addWidget(self.btn_alerts, 6, 2)

        grid.setColumnStretch(2, 1)
        self.card_run.add(grid)
        self.add(self.card_run)

        # ---------------------------------------------------------- 分类
        self.card_cat = widgets.Card("分类规则", "为指定 exe 强制指定分类（优先级高于自动识别）", icon="pie")
        add = QHBoxLayout()
        add.setSpacing(8)
        self.ed_exe = QLineEdit()
        self.ed_exe.setPlaceholderText("可执行文件名，例如 chrome.exe")
        self.ed_exe.setFixedWidth(250)
        add.addWidget(self.ed_exe)
        self.cb_cat = QComboBox()
        self.cb_cat.addItems(classify.all_categories(cfg))
        self.cb_cat.setFixedWidth(150)
        add.addWidget(self.cb_cat)
        b = widgets.ActionButton("添加 / 更新", "Primary", "plus")
        b.clicked.connect(self._add_override)
        add.addWidget(b)
        add.addStretch(1)
        self.card_cat.add(add)

        self.tbl_over = C.make_table(["可执行文件", "指定分类", ""], [300, None, 80],
                                     stretch_col=1, row_h=30)
        self.tbl_over.setMinimumHeight(96)
        self.tbl_over.setMaximumHeight(150)
        self.card_cat.add(self.tbl_over)
        self.card_cat.body.addStretch(1)
        rm = QHBoxLayout()
        rm.addStretch(1)
        self.btn_rm = widgets.ActionButton("删除选中规则", "Ghost", "trash")
        self.btn_rm.clicked.connect(self._remove_override)
        rm.addWidget(self.btn_rm)
        self.card_cat.add(rm)
        self.add(self.card_cat)

        # ---------------------------------------------------------- 数据
        self.card_data = widgets.Card("数据与维护", "历史数据只保存在本机，不上传任何服务器", icon="disk")
        info = QHBoxLayout()
        self.lbl_path = C.hint("")
        info.addWidget(self.lbl_path, 1)
        self.btn_open = widgets.ActionButton("打开数据目录", "Ghost", "folder")
        self.btn_open.clicked.connect(self._open_dir)
        info.addWidget(self.btn_open)
        self.btn_reset = widgets.ActionButton("清空历史与统计", "Danger", "trash")
        self.btn_reset.clicked.connect(self._reset)
        info.addWidget(self.btn_reset)
        self.card_data.add(info)
        self.card_data.add(C.hint("清空会删除 samples/*.bin、usage.json 与报警记录，应用映射文件保留。"))
        self.add(self.card_data)
        self.layout_.addStretch(1)

        self._reload_overrides()
        self._refresh_size()

    # ------------------------------------------------------------------
    def _k(self, text):
        lab = QLabel(text)
        lab.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12.5px;")
        return lab

    def _set(self, key, value):
        self.win.amon.cfg.set(key, value)

    def _toggle_enabled(self, on):
        cfg = self.win.amon.cfg
        cfg.set("enabled", bool(on))
        if on:
            self.win.amon.start()
            self.toast("APP 监控已启动", "ok")
        else:
            self.win.amon.stop()
            self.toast("APP 监控已停止（不再采样与记录）", "warning")

    def _save_interval(self, i):
        ms = self.cb_interval.itemData(i)
        self.win.amon.set_interval(ms)
        self.toast(f"采样间隔已改为 {ms} ms", "ok")

    def _save_keep(self, i):
        days = self.cb_keep.itemData(i)
        self._set("keep_days", int(days))
        self.win.amon.history.purge(int(days))
        self._refresh_size()
        self.toast(f"历史保留 {days} 天，超出部分已清理", "ok")

    def _toggle_hide(self, on):
        self._set("hide_system", bool(on))
        self.toast("实时监控将隐藏系统程序" if on else "实时监控将显示系统程序", "info")

    def _toggle_auto(self, on):
        self._set("auto_category", bool(on))

    # ------------------------------------------------------------------
    def _reload_overrides(self):
        ov = self.win.amon.cfg.get("overrides", {}) or {}
        rows = [[k, v, "删除"] for k, v in sorted(ov.items())]
        C.update_table(self.tbl_over, rows)
        if not rows:
            self.tbl_over.setRowCount(1)
            self.tbl_over.setItem(0, 0, C.cell("暂无自定义规则，全部使用内置识别", theme.MUTED, mono=False))
            self.tbl_over.setSpan(0, 0, 1, 3)

    def _add_override(self):
        exe = (self.ed_exe.text() or "").strip().lower()
        if not exe:
            self.toast("请先填写可执行文件名", "warning")
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        ov = dict(self.win.amon.cfg.get("overrides", {}) or {})
        ov[exe] = self.cb_cat.currentText()
        self.win.amon.cfg.set("overrides", ov)
        self.ed_exe.clear()
        self._reload_overrides()
        self.toast(f"{exe} → {ov[exe]}", "ok")

    def _remove_override(self):
        r = self.tbl_over.currentRow()
        ov = dict(self.win.amon.cfg.get("overrides", {}) or {})
        keys = sorted(ov.keys())
        if r < 0 or r >= len(keys):
            self.toast("请先选择一条规则", "info")
            return
        key = keys[r]
        ov.pop(key, None)
        self.win.amon.cfg.set("overrides", ov)
        self._reload_overrides()
        self.toast(f"已删除 {key}", "ok")

    def _refresh_size(self):
        h = self.win.amon.history
        size = h.size_mb()
        self.lbl_path.setText(f"数据目录：{h.root}   ·   当前占用 {size:.2f} MB")

    def _open_dir(self):
        root = self.win.amon.history.root
        try:
            os.startfile(root)
        except Exception as e:
            self.toast(f"无法打开目录：{e}", "warning")

    def _reset(self):
        box = QMessageBox(self)
        box.setWindowTitle("清空历史")
        box.setText("确定清空全部 APP 监控历史、使用统计与报警记录？")
        box.setInformativeText("此操作不可恢复，应用映射（apps.tsv）会保留。")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText("清空")
        box.button(QMessageBox.StandardButton.No).setText("取消")
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        self.win.amon.reset_history()
        self._refresh_size()
        self.toast("历史数据已清空", "ok")
