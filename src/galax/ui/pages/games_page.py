"""游戏管理页：启动游戏、运行时监控、会话记录与对比"""
import os
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...core import games as games_mod, logbook, settings
from .. import theme, widgets
from ..dialogs import TextViewerDialog
from .base import BasePage


class GamesPage(BasePage):
    SUBTITLE = "游戏启动、运行时 GPU 状态、会话性能记录与横向对比（FPS 需 PresentMon）"

    def build(self):
        self.lib = games_mod.GameLibrary()
        self.add(self._fps_note())
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._library_card(), 0, 0)
        grid.addWidget(self._runtime_card(), 0, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.add(grid)
        self.add(self._sessions_card())
        self.layout_.addStretch(1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(2000)
        self._reload_library()
        self._reload_sessions()

    # ---------------------------------------------------------------- FPS 说明
    def _fps_note(self):
        card = widgets.Card(padding=13)
        lay = QHBoxLayout()
        lay.setSpacing(9)
        ok = self.lib.fps_available()
        lay.addWidget(widgets.Icon("check" if ok else "warn", 15,
                                   theme.OK if ok else theme.WARN))
        if ok:
            txt = "已检测到 PresentMon，游戏运行时会自动采集真实 FPS（PresentMon CSV 解析）。"
            color = theme.OK
        else:
            txt = ("未检测到 PresentMon.exe：FPS 无法采集（不使用估算值）。"
                   "将 PresentMon.exe 放到程序目录或 tools\\ 子目录后重启本软件即可自动启用。")
            color = theme.WARN
        lab = QLabel(txt)
        lab.setWordWrap(True)
        lab.setStyleSheet(f"color:{color}; font-size:11.5px;")
        lay.addWidget(lab, 1)
        if not ok:
            b = widgets.ActionButton("打开 tools 目录", "Ghost", "folder")
            b.clicked.connect(self._open_tools)
            lay.addWidget(b)
        card.body.addLayout(lay)
        return card

    def _open_tools(self):
        d = os.path.join(settings.app_root(), "tools")
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ---------------------------------------------------------------- 游戏库
    def _library_card(self):
        card = widgets.Card("游戏库", "添加可执行文件后可直接启动并记录性能", "gamepad")
        row = QHBoxLayout()
        row.setSpacing(8)
        b_add = widgets.ActionButton("添加游戏", "Primary", "plus")
        b_add.clicked.connect(self._add_game)
        row.addWidget(b_add)
        b_launch = widgets.ActionButton("启动所选", "Ghost", "play")
        b_launch.clicked.connect(self._launch_selected)
        row.addWidget(b_launch)
        b_del = widgets.ActionButton("移除", "Ghost", "trash")
        b_del.clicked.connect(self._remove_selected)
        row.addWidget(b_del)
        row.addStretch(1)
        card.body.addLayout(row)

        self.game_table = QTableWidget(0, 3)
        self.game_table.setHorizontalHeaderLabels(["游戏", "累计时长", "路径"])
        self.game_table.verticalHeader().setVisible(False)
        self.game_table.setShowGrid(False)
        self.game_table.setFixedHeight(190)
        hh = self.game_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.game_table.doubleClicked.connect(lambda _: self._launch_selected())
        self._style_table(self.game_table)
        card.add(self.game_table)
        card.body.addStretch(1)
        return card

    def _add_game(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择游戏可执行文件", "",
                                             "可执行文件 (*.exe)")
        if not path:
            return
        g, msg = self.lib.add(path)
        if g:
            self.toast(f"已添加：{g['name']}", "ok")
            self._reload_library()
        else:
            self.toast(msg, "warn")

    def _selected_game(self):
        row = self.game_table.currentRow()
        if row < 0 or row >= len(self.lib.games):
            return None
        return self.lib.games[row]

    def _launch_selected(self):
        g = self._selected_game()
        if not g:
            self.toast("请先在列表中选择一个游戏", "warn")
            return
        ok, msg = self.lib.launch(g["path"])
        self.toast(msg, "ok" if ok else "danger", 4000)
        self._tick()

    def _remove_selected(self):
        g = self._selected_game()
        if not g:
            return
        self.lib.remove(g["path"])
        self._reload_library()
        self.toast(f"已移除：{g['name']}", "info")

    def _reload_library(self):
        self.game_table.setRowCount(len(self.lib.games))
        for r, g in enumerate(self.lib.games):
            self.game_table.setItem(r, 0, QTableWidgetItem(g.get("name", "?")))
            secs = g.get("playtime", 0) or 0
            self.game_table.setItem(r, 1, QTableWidgetItem(self._hms(secs)))
            self.game_table.setItem(r, 2, QTableWidgetItem(g.get("path", "")))
        if not self.lib.games:
            self.game_table.setRowCount(1)
            self.game_table.setItem(0, 0, QTableWidgetItem("（还没有添加游戏，点击「添加游戏」）"))
            self.game_table.setSpan(0, 0, 1, 3)

    @staticmethod
    def _hms(secs):
        secs = int(secs or 0)
        h, rem = divmod(secs, 3600)
        m, s = divmod(rem, 60)
        if h:
            return f"{h} 小时 {m} 分"
        if m:
            return f"{m} 分 {s} 秒"
        return f"{s} 秒"

    # ---------------------------------------------------------------- 运行时
    def _runtime_card(self):
        card = widgets.Card("运行时状态", "游戏在跑时自动关联 GPU 读数", "cpu")
        self.run_title = QLabel("未检测到正在运行的游戏")
        self.run_title.setStyleSheet(f"color:{theme.TEXT}; font-size:13px; font-weight:600;")
        self.run_title.setWordWrap(True)
        card.add(self.run_title)
        self.run_badge = widgets.Badge("空闲", "idle")
        badge_row = QHBoxLayout()
        badge_row.addWidget(self.run_badge)
        badge_row.addStretch(1)
        card.body.addLayout(badge_row)

        self.rt = {}
        for key, label in (("time", "运行时长"), ("util", "GPU 使用率"), ("temp", "GPU 温度"),
                           ("power", "GPU 功耗"), ("clock", "核心频率"), ("vram", "显存占用"),
                           ("fps", "游戏 FPS")):
            kv = widgets.KeyValueRow(label, "--", mono=True)
            card.add(kv)
            self.rt[key] = kv

        row = QHBoxLayout()
        row.setSpacing(8)
        b_end = widgets.ActionButton("结束记录", "Ghost", "close")
        b_end.clicked.connect(self._end_session)
        row.addWidget(b_end)
        b_log = widgets.ActionButton("查看游戏日志", "Ghost", "disk")
        b_log.clicked.connect(self._show_log)
        row.addWidget(b_log)
        row.addStretch(1)
        card.body.addLayout(row)
        card.body.addStretch(1)
        return card

    def _end_session(self):
        rec = self.lib.end_session()
        if not rec:
            self.toast("当前没有进行中的记录", "info")
            return
        self.toast(f"已保存本次会话：时长 {self._hms(rec['duration'])}", "ok")
        self._reload_sessions()
        self._reload_library()

    def _show_log(self):
        events = logbook.read_events(100, category="game")
        lines = [f"{e.get('time')}  {e.get('message')}"
                 + (f"  |  {e.get('detail')}" if e.get("detail") else "")
                 for e in reversed(events)]
        TextViewerDialog(self.win, "游戏记录日志", "\n".join(lines) or "暂无记录",
                         f"文件：{logbook.events_path()}").exec()

    def _tick(self):
        a = self.lib.active
        s = self.win.last_sample or {}
        if not a:
            running = self.lib.running_game()
            if running:
                self.run_title.setText(f"{running['name']}（已在运行，未开始记录）")
                self.run_badge.set_kind("warn", "运行中 · 未记录")
            else:
                self.run_title.setText("未检测到正在运行的游戏")
                self.run_badge.set_kind("idle", "空闲")
            for kv in self.rt.values():
                kv.set_value("--")
            return

        dur = int(time.time() - a["start"])
        self.run_title.setText(a.get("name") or "游戏")
        self.run_badge.set_kind("ok", "记录中")
        self.rt["time"].set_value(self._hms(dur))
        self.rt["util"].set_value(f"{s.get('gpu_util')} %" if s.get("gpu_util") is not None else "--")
        self.rt["temp"].set_value(f"{s.get('temp')} °C" if s.get("temp") is not None else "--")
        self.rt["power"].set_value(f"{s.get('power')} W" if s.get("power") is not None else "--")
        self.rt["clock"].set_value(
            f"{s.get('clock_core')} MHz" if s.get("clock_core") is not None else "--")
        if s.get("mem_used") and s.get("mem_total"):
            self.rt["vram"].set_value(f"{s['mem_used']} / {s['mem_total']} MB")
        else:
            self.rt["vram"].set_value("--")
        if self.lib.fps:
            self.rt["fps"].set_value(f"{self.lib.fps:.1f}")
        else:
            self.rt["fps"].set_value("不可用（无 PresentMon）" if not self.lib.fps_available() else "采集启动中")

    # ---------------------------------------------------------------- 会话
    def _sessions_card(self):
        card = widgets.Card("会话性能记录", "每次游戏会话的真实统计，可选中两行进行对比", "chart")
        row = QHBoxLayout()
        row.setSpacing(8)
        b_cmp = widgets.ActionButton("对比所选两次会话", "Primary", "chart")
        b_cmp.clicked.connect(self._compare)
        row.addWidget(b_cmp)
        b_ref = widgets.ActionButton("刷新", "Ghost", "refresh")
        b_ref.clicked.connect(self._reload_sessions)
        row.addWidget(b_ref)
        row.addStretch(1)
        card.body.addLayout(row)

        self.session_table = QTableWidget(0, 7)
        self.session_table.setHorizontalHeaderLabels(
            ["游戏", "开始时间", "时长", "平均使用率", "峰值温度", "峰值功耗", "平均 FPS"])
        self.session_table.verticalHeader().setVisible(False)
        self.session_table.setShowGrid(False)
        self.session_table.setFixedHeight(220)
        self.session_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.session_table.setSelectionMode(
            QTableWidget.SelectionMode.ExtendedSelection)
        sh = self.session_table.horizontalHeader()
        sh.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        sh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._style_table(self.session_table)
        card.add(self.session_table)
        return card

    def _reload_sessions(self):
        rows = self.lib.comparison()
        self.session_table.setRowCount(len(rows))
        for r, d in enumerate(rows):
            vals = [d.get("game") or "?",
                    d.get("start") or "--",
                    self._hms(d.get("duration")),
                    f"{d['avg_util']} %" if d.get("avg_util") is not None else "--",
                    f"{d['temp_max']} °C" if d.get("temp_max") is not None else "--",
                    f"{d['power_max']} W" if d.get("power_max") is not None else "--",
                    f"{d['avg_fps']:.1f}" if d.get("avg_fps") is not None else "不可用"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if c >= 3:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.session_table.setItem(r, c, it)
        if not rows:
            self.session_table.setRowCount(1)
            self.session_table.setItem(0, 0, QTableWidgetItem(
                "（暂无会话记录，启动一次游戏后自动生成）"))
            self.session_table.setSpan(0, 0, 1, 7)

    def _compare(self):
        rows = sorted({i.row() for i in self.session_table.selectedItems()})
        data = self.lib.comparison()
        if len(rows) != 2 or len(data) < 2:
            self.toast("请按住 Ctrl 选中两条会话记录再对比", "warn")
            return
        a, b = data[rows[0]], data[rows[1]]

        def line(label, key, unit="", d=0):
            va, vb = a.get(key), b.get(key)
            if va is None or vb is None:
                return f"{label}：{'--'}  /  {'--'}（含不可用项）"
            diff = vb - va
            return f"{label}：{va:.{d}f}{unit}  →  {vb:.{d}f}{unit}   差 {diff:+.{d}f}{unit}"

        text = [
            f"会话 A：{a.get('game')}  {a.get('start')}  时长 {self._hms(a.get('duration'))}",
            f"会话 B：{b.get('game')}  {b.get('start')}  时长 {self._hms(b.get('duration'))}",
            "",
            line("平均 GPU 使用率", "avg_util", " %", 1),
            line("峰值温度", "temp_max", " °C", 0),
            line("峰值功耗", "power_max", " W", 1),
            line("平均 FPS", "avg_fps", "", 1),
            "",
            "说明：差值为 B 相对 A 的变化；FPS 仅在存在 PresentMon 采集时才有数值。",
        ]
        TextViewerDialog(self.win, "游戏性能对比", "\n".join(text),
                         "数据来自本机会话记录").exec()

    # ---------------------------------------------------------------- 公共
    @staticmethod
    def _style_table(table):
        table.setStyleSheet(f"""
            QTableWidget {{ background:transparent; border:none; color:{theme.TEXT_DIM};
                            font-size:12px; }}
            QHeaderView::section {{ background:transparent; color:{theme.MUTED}; border:none;
                            border-bottom:1px solid {theme.BORDER}; padding:6px 8px;
                            font-size:11px; }}
            QTableWidget::item {{ border-bottom:1px solid {theme.ROW_LINE}; padding:4px 8px; }}
            QTableWidget::item:selected {{ background:rgba(37,208,240,0.12); color:{theme.TEXT}; }}
        """)

    # ---------------------------------------------------------------- 刷新
    def on_sample(self, s):
        if self.lib.active:
            self.lib.sample(s)
        self._tick()

    def on_show(self):
        self._reload_library()
        self._reload_sessions()
        self._tick()
