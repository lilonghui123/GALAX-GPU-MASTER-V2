"""系统工具页：开机启动、后台进程、异常检测、运行日志、软件更新、一键恢复"""
import datetime
import os
import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from ...core import logbook, settings, systools, tuning
from ...version import APP_VERSION, VERSION_DISPLAY
from .. import theme, widgets
from ..dialogs import TextViewerDialog
from ..worker import Worker
from .base import BasePage


class ToolsPage(BasePage):
    SUBTITLE = "显卡异常与驱动冲突检测、开机启动管理、后台进程、运行日志与软件更新"

    def build(self):
        # 检测与进程列表都要走 PnP/事件日志/psutil，单次 2~3 秒，放在 build 里会
        # 直接卡住主线程（点一下侧栏就是四五秒无响应）。这里只铺骨架，数据交给
        # on_show 触发后台线程，页面本身先出现。
        self._detect_results = []
        self._detect_worker = None
        self._proc_worker = None
        self._detect_started = False
        self._proc_started = False
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._detect_card(), 0, 0)
        grid.addWidget(self._startup_card(), 0, 1)
        grid.addWidget(self._process_card(), 1, 0)
        grid.addWidget(self._misc_card(), 1, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.add(grid)
        self.add(self._log_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 检测
    def _detect_card(self):
        card = widgets.Card("显卡异常与驱动冲突检测", "基于 PnP、服务状态、事件日志与传感器读数", "shield")
        row = QHBoxLayout()
        row.setSpacing(8)
        b = widgets.ActionButton("重新检测", "Primary", "refresh")
        b.clicked.connect(self.run_detect)
        row.addWidget(b)
        b2 = widgets.ActionButton("导出检测报告", "Ghost", "save")
        b2.clicked.connect(self._export_report)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)

        self.detect_box = QVBoxLayout()
        self.detect_box.setSpacing(2)
        card.body.addLayout(self.detect_box)
        self._detect_hint = QLabel("检测将在打开页面后自动开始（约 2~3 秒）")
        self._detect_hint.setWordWrap(True)
        self._detect_hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.detect_box.addWidget(self._detect_hint)
        return card

    # 占位提示（检测/读取进行中）
    def _set_detect_hint(self, text, color=None):
        self._detect_hint.setText(text)
        self._detect_hint.setStyleSheet(
            f"color:{color or theme.MUTED}; font-size:11.5px;")

    def run_detect(self):
        """后台跑检测，检测完再回主线程填表；重复点击不会叠加任务。"""
        if self._detect_worker is not None and self._detect_worker.isRunning():
            return
        self._detect_started = True
        while self.detect_box.count():
            item = self.detect_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._detect_hint = QLabel("正在检测显卡状态…")
        self._detect_hint.setWordWrap(True)
        self._detect_hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.detect_box.addWidget(self._detect_hint)
        w = Worker(systools.detect_conflicts)
        w.done.connect(self._on_detect)
        w.failed.connect(lambda m: self._set_detect_hint(f"检测失败：{m}", theme.DANGER))
        self._detect_worker = w
        w.start()

    def _on_detect(self, results):
        self._detect_results = results or []
        while self.detect_box.count():
            item = self.detect_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for r in self._detect_results:
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 4, 0, 4)
            lay.setSpacing(8)
            color = {"ok": theme.OK, "warn": theme.WARN, "danger": theme.DANGER}.get(
                r.get("level"), theme.MUTED)
            lay.addWidget(widgets.Icon("check" if r.get("ok") else "warn", 13, color))
            n = QLabel(r.get("name", ""))
            n.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
            n.setFixedWidth(150)
            lay.addWidget(n)
            d = QLabel(r.get("detail", ""))
            d.setWordWrap(True)
            d.setStyleSheet(f"color:{color}; font-size:11.5px;")
            lay.addWidget(d, 1)
            self.detect_box.addWidget(box)
        if not self._detect_results:
            lab = QLabel("未发现异常项")
            lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            self.detect_box.addWidget(lab)

    def _export_report(self):
        base = os.path.join(settings.data_dir(), "reports")
        os.makedirs(base, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, "导出检测报告",
                                             os.path.join(base, "galax_check.txt"),
                                             "文本文件 (*.txt)")
        if not path:
            return
        i = self.identity
        lines = [f"{VERSION_DISPLAY} 检测报告",
                 f"时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
                 f"显卡：{i.gpu_name}",
                 f"驱动：NVIDIA {i.driver_nv} / Windows {i.driver_win}（{i.driver_inf}）",
                 f"VBIOS：{i.vbios}",
                 "", "检测项："]
        for r in self._detect_results:
            lines.append(f"[{'OK' if r.get('ok') else r.get('level', 'WARN').upper()}] "
                         f"{r.get('name')}：{r.get('detail')}")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            self.toast("检测报告已导出", "ok")
        except Exception as e:
            self.toast(f"导出失败：{e}", "danger")

    # ---------------------------------------------------------------- 启动项
    def _startup_card(self):
        card = widgets.Card("开机启动管理", "读取 HKCU/HKLM Run 与启动文件夹", "power")
        self.startup_table = QTableWidget(0, 3)
        self.startup_table.setHorizontalHeaderLabels(["名称", "位置", "启用"])
        self.startup_table.verticalHeader().setVisible(False)
        self.startup_table.setShowGrid(False)
        self.startup_table.setFixedHeight(178)
        sh = self.startup_table.horizontalHeader()
        sh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        sh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        sh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.startup_table.setColumnWidth(2, 70)
        self._style_table(self.startup_table)
        card.add(self.startup_table)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.self_switch = widgets.ToggleSwitch(systools.startup_enabled())
        self.self_switch.toggled.connect(self._toggle_self)
        row.addWidget(self.self_switch)
        lab = QLabel("本软件开机启动（最小化到托盘）")
        lab.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
        row.addWidget(lab)
        row.addStretch(1)
        b = widgets.ActionButton("刷新列表", "Ghost", "refresh")
        b.clicked.connect(self._reload_startup)
        row.addWidget(b)
        card.body.addLayout(row)
        self._reload_startup()
        return card

    def _reload_startup(self):
        items = systools.list_startup()
        self.startup_table.setRowCount(len(items))
        for r, it in enumerate(items):
            self.startup_table.setItem(r, 0, QTableWidgetItem(it.get("name", "")))
            self.startup_table.setItem(r, 1, QTableWidgetItem(it.get("scope", "")))
            sw = widgets.ToggleSwitch(bool(it.get("enabled")))
            sw.toggled.connect(lambda on, item=it, s=sw: self._toggle_item(item, on, s))
            holder = QWidget()
            h = QHBoxLayout(holder)
            h.setContentsMargins(0, 0, 8, 0)
            h.addStretch(1)
            h.addWidget(sw)
            self.startup_table.setCellWidget(r, 2, holder)
        if not items:
            self.startup_table.setRowCount(1)
            self.startup_table.setItem(0, 0, QTableWidgetItem("（未发现启动项）"))
            self.startup_table.setSpan(0, 0, 1, 3)

    def _toggle_item(self, item, on, switch):
        ok, msg = systools.set_startup_enabled(item, on)
        if not ok:
            switch.blockSignals(True)
            switch.setChecked(not on)
            switch.blockSignals(False)
            self.toast(msg, "warn", 4200)
        else:
            self.toast(f"{'已启用' if on else '已禁用'}：{item['name']}", "ok")

    def _toggle_self(self, on):
        if on:
            exe = sys.executable if getattr(sys, "frozen", False) else None
            if not exe:
                self.self_switch.blockSignals(True)
                self.self_switch.setChecked(False)
                self.self_switch.blockSignals(False)
                self.toast("源码模式下无法注册开机启动，请使用打包后的程序", "warn", 4200)
                return
            ok, msg = systools.add_self_to_startup(exe)
        else:
            ok, msg = systools.remove_self_from_startup()
        self.toast(msg, "ok" if ok else "warn")
        if not ok:
            self.self_switch.blockSignals(True)
            self.self_switch.setChecked(not on)
            self.self_switch.blockSignals(False)

    # ---------------------------------------------------------------- 进程
    def _process_card(self):
        card = widgets.Card("后台进程（按 GPU 显存占用排序）", "显存占用来自 NVML，其余来自 psutil", "cpu")
        row = QHBoxLayout()
        row.setSpacing(8)
        b = widgets.ActionButton("刷新进程", "Primary", "refresh")
        b.clicked.connect(self._reload_processes)
        row.addWidget(b)
        b2 = widgets.ActionButton("结束所选进程", "Danger", "close")
        b2.clicked.connect(self._kill_process)
        row.addWidget(b2)
        row.addStretch(1)
        self.proc_hint = QLabel("")
        self.proc_hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        row.addWidget(self.proc_hint)
        card.body.addLayout(row)

        self.proc_table = QTableWidget(0, 4)
        self.proc_table.setHorizontalHeaderLabels(["进程", "PID", "GPU 显存", "内存"])
        self.proc_table.verticalHeader().setVisible(False)
        self.proc_table.setShowGrid(False)
        self.proc_table.setFixedHeight(178)
        self.proc_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        ph = self.proc_table.horizontalHeader()
        ph.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in (1, 2, 3):
            ph.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self._style_table(self.proc_table)
        card.add(self.proc_table)
        self._procs = []
        self.proc_hint.setText("打开页面后自动读取（约 1 秒）")
        return card

    def _reload_processes(self):
        """psutil 遍历 + NVML 显存查询要 1 秒以上，同样放到后台线程。"""
        if self._proc_worker is not None and self._proc_worker.isRunning():
            return
        self._proc_started = True
        self.proc_hint.setText("正在读取进程列表…")
        w = Worker(systools.gpu_processes)
        w.done.connect(self._on_processes)
        w.failed.connect(lambda m: self.proc_hint.setText(f"读取失败：{m}"))
        self._proc_worker = w
        w.start()

    def _on_processes(self, rows):
        self._procs = (rows or [])[:80]
        t = self.proc_table
        ph = t.horizontalHeader()
        # 先关掉重绘、把“按内容自适应”的列临时改成固定宽：否则每插一个单元格都要
        # 重算一遍所有列宽，80 行 × 4 列会把主线程拖住三秒多（就是“点一下卡半天”）。
        t.setUpdatesEnabled(False)
        for c in (1, 2, 3):
            ph.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        t.setRowCount(len(self._procs))
        gpu_count = 0
        for r, p in enumerate(self._procs):
            t.setItem(r, 0, QTableWidgetItem(p["name"]))
            t.setItem(r, 1, QTableWidgetItem(str(p["pid"])))
            gpu = f"{p['gpu_mb']} MB" if p.get("gpu_mb") is not None else "--"
            if p.get("gpu_mb"):
                gpu_count += 1
            t.setItem(r, 2, QTableWidgetItem(gpu))
            t.setItem(r, 3, QTableWidgetItem(f"{p['rss_mb']} MB"))
        for c in (1, 2, 3):
            ph.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        t.setUpdatesEnabled(True)
        has_gpu_info = any(p.get("gpu_mb") is not None for p in self._procs)
        if self._procs and not has_gpu_info:
            self.proc_hint.setText(f"共 {len(self._procs)} 个进程 · 当前驱动未提供每进程显存占用")
        else:
            self.proc_hint.setText(f"共 {len(self._procs)} 个进程 · {gpu_count} 个正在使用 GPU")

    def _kill_process(self):
        row = self.proc_table.currentRow()
        if row < 0 or row >= len(self._procs):
            self.toast("请先选择一个进程", "warn")
            return
        p = self._procs[row]
        if QMessageBox.question(self, "结束进程",
                                f"确定结束 {p['name']}（PID {p['pid']}）？\n未保存的数据可能丢失。",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                ) != QMessageBox.StandardButton.Yes:
            return
        ok, msg = systools.kill_process(p["pid"])
        self.toast(msg, "ok" if ok else "danger")
        self._reload_processes()

    # ---------------------------------------------------------------- 其他
    def _misc_card(self):
        card = widgets.Card("软件更新与恢复", "更新检查使用可配置的清单地址", "download")
        self.upd_label = QLabel(f"当前版本 {APP_VERSION}（{VERSION_DISPLAY}）")
        self.upd_label.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
        card.add(self.upd_label)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("检查软件更新", "Primary", "refresh")
        b1.clicked.connect(self._check_update)
        row.addWidget(b1)
        b2 = widgets.ActionButton("清空历史日志", "Ghost", "trash")
        b2.clicked.connect(self._trim_logs)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)

        note = QLabel("「一键恢复默认」会把功耗上限恢复到出厂值、解除频率锁定，"
                      "并把本软件的所有设置重置为初始状态（不含驱动与显卡 BIOS）。")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(note)
        brow = QHBoxLayout()
        b3 = widgets.ActionButton("一键恢复默认设置", "Danger", "power")
        b3.clicked.connect(self._restore_all)
        brow.addWidget(b3)
        brow.addStretch(1)
        card.body.addLayout(brow)
        card.body.addStretch(1)
        return card

    def _check_update(self):
        self.upd_label.setText("正在检查软件更新…")
        w = Worker(systools.check_self_update)
        w.done.connect(self._update_result)
        w.failed.connect(lambda m: self.upd_label.setText(f"检查失败：{m}"))
        self._upd_worker = w
        w.start()

    def _update_result(self, res):
        data, msg = res
        self.upd_label.setText(msg)
        if data and data.get("url"):
            if QMessageBox.question(self, "发现新版本",
                                    f"{msg}\n\n是否打开下载页面？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                    ) == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(data["url"]))

    def _trim_logs(self):
        days = int(self.cfg.get("keep_days", 30) or 30)
        logbook.trim_events(days)
        self.toast(f"已清理 {days} 天前的事件记录", "ok")

    def _restore_all(self):
        if QMessageBox.question(
                self, "一键恢复默认",
                "将执行：\n· GPU 功耗上限恢复出厂值、解除频率锁定\n· 本软件设置恢复初始值\n\n是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        ok, msg = tuning.restore_defaults()
        from ...core import settings as settings_mod
        self.cfg.data = dict(settings_mod.DEFAULTS)
        self.cfg.save()
        self.toast(("GPU 已恢复默认；" if ok else "GPU 恢复失败（可能缺少权限）；")
                   + "软件设置已重置", "ok" if ok else "warn", 5000)

    # ---------------------------------------------------------------- 日志
    def _log_card(self):
        card = widgets.Card("显卡运行日志", "记录所有调节、驱动、系统与游戏事件", "disk")
        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("查看事件日志", "Primary", "disk")
        b1.clicked.connect(self._show_events)
        row.addWidget(b1)
        b2 = widgets.ActionButton("导出为 CSV", "Ghost", "save")
        b2.clicked.connect(self._export_events)
        row.addWidget(b2)
        b3 = widgets.ActionButton("打开日志目录", "Ghost", "folder")
        b3.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(settings.logs_dir())))
        row.addWidget(b3)
        row.addStretch(1)
        card.body.addLayout(row)

        self.log_summary = QLabel("")
        self.log_summary.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(self.log_summary)
        self._refresh_summary()
        return card

    def _refresh_summary(self):
        ev = logbook.read_events(100000)
        if not ev:
            self.log_summary.setText("暂无事件记录")
            return
        last = ev[-1]
        by_cat = {}
        for e in ev:
            by_cat[e.get("category")] = by_cat.get(e.get("category"), 0) + 1
        cats = "、".join(f"{k} {v}" for k, v in by_cat.items())
        self.log_summary.setText(f"共 {len(ev)} 条事件（{cats}） · 最近：{last.get('time')} "
                                 f"{last.get('message')}")

    def _show_events(self):
        events = logbook.read_events(400)
        lines = [f"{e.get('time')}  [{e.get('category')}][{e.get('level')}]  {e.get('message')}"
                 + (f"\n      {e.get('detail')}" if e.get("detail") else "")
                 for e in reversed(events)]
        TextViewerDialog(self.win, "显卡运行日志", "\n".join(lines) or "暂无事件记录",
                         f"文件：{logbook.events_path()}").exec()

    def _export_events(self):
        base = self.cfg.get("last_export_dir") or settings.data_dir()
        path, _ = QFileDialog.getSaveFileName(self, "导出事件日志",
                                             os.path.join(base, "galax_events.csv"),
                                             "CSV 文件 (*.csv)")
        if not path:
            return
        n = logbook.export_events(path)
        self.cfg.set("last_export_dir", os.path.dirname(path))
        self.toast(f"已导出 {n} 条事件", "ok")

    # ---------------------------------------------------------------- 公共
    @staticmethod
    def _style_table(table):
        table.setStyleSheet(f"""
            QTableWidget {{ background:transparent; border:none; color:{theme.TEXT_DIM};
                            font-size:11.5px; }}
            QHeaderView::section {{ background:transparent; color:{theme.MUTED}; border:none;
                            border-bottom:1px solid {theme.BORDER}; padding:5px 8px;
                            font-size:11px; }}
            QTableWidget::item {{ border-bottom:1px solid {theme.ROW_LINE}; padding:3px 8px; }}
            QTableWidget::item:selected {{ background:rgba(37,208,240,0.12); color:{theme.TEXT}; }}
        """)

    def on_show(self):
        self._refresh_summary()
        if not self._detect_started:
            self.run_detect()
        if not self._proc_started:
            self._reload_processes()
