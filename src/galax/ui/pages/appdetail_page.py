"""单 APP 详情：身份 / 当前占用 / 1 小时、24 小时、7 天曲线 / 进程列表"""
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QVBoxLayout, QWidget)

from ...core.appmon import classify, procmgr, winproc
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

RANGES = [("1 小时", 3600), ("24 小时", 86400), ("7 天", 7 * 86400)]


class AppDetailPage(BasePage):
    SUBTITLE = "单应用视图：当前占用、历史曲线、进程明细与安全处置"

    def build(self):
        self.exe = ""
        self.seconds = 3600
        self._sig_cache = {}
        self._last_refresh = 0

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(QLabel("选择应用"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(300)
        self.combo.setMaxVisibleItems(18)
        self.combo.currentIndexChanged.connect(self._on_combo)
        head.addWidget(self.combo)
        self.btn_fav = widgets.ActionButton("收藏", "Ghost", "star")
        self.btn_fav.clicked.connect(self._toggle_fav)
        head.addWidget(self.btn_fav)
        self.btn_open = widgets.ActionButton("打开文件位置", "Ghost", "folder")
        self.btn_open.clicked.connect(self._open_location)
        head.addWidget(self.btn_open)
        self.btn_kill = widgets.ActionButton("结束该应用全部进程", "Danger", "stop")
        self.btn_kill.clicked.connect(self._kill_all)
        head.addWidget(self.btn_kill)
        head.addStretch(1)
        self.add(head)

        # ---------------------------------------------------------- 概览
        self.card_id = widgets.Card("应用信息", icon="apps")
        grid = QHBoxLayout()
        grid.setSpacing(30)
        self.info_l = C.InfoGrid([("exe", "可执行文件"), ("path", "完整路径"),
                                  ("pub", "发布者"), ("sig", "数字签名")], key_width=72)
        self.info_r = C.InfoGrid([("cat", "应用分类"), ("pids", "进程数"),
                                  ("start", "启动时间"), ("up", "运行时长")], key_width=64)
        grid.addWidget(self.info_l, 3)
        grid.addWidget(self.info_r, 2)
        self.card_id.add(grid)
        self.add(self.card_id)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_cpu = widgets.StatTile("CPU", "%", "cpu", theme.ACCENT, big=False)
        self.t_gpu = widgets.StatTile("GPU", "%", "chip", theme.VIOLET, big=False)
        self.t_vram = widgets.StatTile("显存", "", "layers", theme.WARN, big=False)
        self.t_mem = widgets.StatTile("内存", "", "disk", theme.OK, big=False)
        self.t_power = widgets.StatTile("功耗估算", "W", "bolt", theme.DANGER, big=False)
        for t in (self.t_cpu, self.t_gpu, self.t_vram, self.t_mem, self.t_power):
            tiles.addWidget(t, 1)
        self.add(tiles)

        # ---------------------------------------------------------- 曲线
        chart_head = QHBoxLayout()
        chart_head.addWidget(QLabel("历史曲线"))
        self.seg = widgets.SegmentedControl([r[0] for r in RANGES], "1 小时")
        self.seg.setFixedWidth(240)
        self.seg.changed.connect(self._change_range)
        chart_head.addWidget(self.seg)
        chart_head.addStretch(1)
        self.badge_pts = widgets.Badge("0 点", "idle")
        chart_head.addWidget(self.badge_pts)
        self.add(chart_head)

        self.card_cpu = widgets.Card("CPU / GPU 占用", "每秒采样；1 小时内的数据来自内存环形缓冲", icon="activity")
        self.chart = widgets.LineChart([("cpu", "CPU %"), ("gpu", "GPU %")], y_range=(0, 100))
        self.chart.setFixedHeight(214)
        self.card_cpu.add(self.chart)
        self.add(self.card_cpu)

        self.card_mem = widgets.Card("内存 / 显存", "私有工作集与实际专用显存", icon="layers")
        self.chart_mem = widgets.LineChart([("mem", "内存 MB"), ("vram", "显存 MB")],
                                           y_range=(0, 1024))
        self.chart_mem.setFixedHeight(196)
        self.card_mem.add(self.chart_mem)
        self.add(self.card_mem)

        # ---------------------------------------------------------- 进程
        self.card_proc = widgets.Card("该应用的进程", "结束进程前需要两次确认", icon="list")
        bar = QHBoxLayout()
        self.proc_hint = C.hint("")
        bar.addWidget(self.proc_hint, 1)
        self.btn_kill_one = widgets.ActionButton("结束选中进程", "Ghost", "stop")
        self.btn_kill_one.clicked.connect(self._kill_selected)
        bar.addWidget(self.btn_kill_one)
        self.card_proc.add(bar)
        self.table = C.make_table(["PID", "线程", "CPU", "GPU", "显存", "内存", "状态", "窗口标题"],
                                  [70, 60, 70, 70, 96, 96, 80, None], stretch_col=7, row_h=30)
        self.table.setMinimumHeight(180)
        self.card_proc.add(self.table)
        self.add(self.card_proc)

        self.win.amon.updated.connect(self._on_update)
        t = QTimer(self)
        t.timeout.connect(self._slow_tick)
        t.start(3000)

    # ------------------------------------------------------------------ 选择
    def on_show(self):
        self._reload_combo()
        self._refresh()

    def select_app(self, exe):
        self.exe = exe or ""
        self._reload_combo(select=self.exe)
        self._refresh(force=True)

    def _reload_combo(self, select=None):
        target = (select or self.exe or "").lower()
        apps = sorted(self.win.amon.apps(), key=lambda a: -(a.cpu or 0))
        self.combo.blockSignals(True)
        self.combo.clear()
        idx = -1
        for a in apps:
            self.combo.addItem(f"{a.name}   ·   {os.path.basename(a.exe or '')}", a.exe)
            if a.exe.lower() == target:
                idx = self.combo.count() - 1
        known = self.win.amon.history.known_apps(int(self.win.amon.cfg.get("keep_days", 7)))
        have = set((a.exe or "").lower() for a in apps)
        for exe, name, _cnt in known:
            if exe.lower() in have:
                continue
            self.combo.addItem(f"{name}（历史记录）", exe)
            if exe.lower() == target and idx < 0:
                idx = self.combo.count() - 1
        if idx < 0 and self.combo.count():
            idx = 0
        if idx >= 0:
            self.combo.setCurrentIndex(idx)
            self.exe = self.combo.itemData(idx) or ""
        self.combo.blockSignals(False)

    def _on_combo(self, i):
        if i < 0:
            return
        self.exe = self.combo.itemData(i) or ""
        self._sig_cache.pop(self.exe, None)
        self._refresh(force=True)

    # ------------------------------------------------------------------ 刷新
    def _change_range(self, label):
        self.seconds = dict(RANGES)[label]
        self._refresh(force=True)

    def _on_update(self, p):
        if self.isVisible() and self.exe:
            self._refresh()

    def _slow_tick(self):
        if self.isVisible() and self.combo.count() == 0:
            self._reload_combo()
        if self.isVisible() and self.exe:
            self._refresh()

    def _refresh(self, force=False):
        exe = self.exe
        if not exe:
            return
        app = self.win.amon.app_by_exe(exe)
        self.info_l.set("exe", os.path.basename(exe) or "--")
        self.info_l.set("path", exe)
        if exe not in self._sig_cache:
            status, publisher = winproc.verify_signature(exe)
            self._sig_cache[exe] = (status, publisher)
        status, publisher = self._sig_cache[exe]
        self.info_l.set("pub", publisher or "未知")
        self.info_l.set("sig", status, theme.OK if status == "已验证" else theme.WARN)
        if app is None:
            self.info_r.set("cat", "未在运行")
            self.info_r.set("pids", "0")
            self.info_r.set("start", "--")
            self.info_r.set("up", "--")
            for t in (self.t_cpu, self.t_gpu, self.t_vram, self.t_mem, self.t_power):
                t.set_value("--")
        else:
            self.info_r.set("cat", app.category)
            self.info_r.set("pids", f"{app.count} 个")
            if app.uptime:
                self.info_r.set("start", C.fmt_time(time.time() - app.uptime), mono=True)
                self.info_r.set("up", C.fmt_dur(app.uptime), mono=True)
            else:
                self.info_r.set("start", "N/A")
                self.info_r.set("up", "N/A")
            self.t_cpu.set_value(C.fmt_pct(app.cpu))
            self.t_gpu.set_value(C.fmt_pct(app.gpu))
            self.t_vram.set_value(C.fmt_mb(app.vram_mb))
            self.t_mem.set_value(C.fmt_mb(app.mem_mb))
            self.t_power.set_value("--" if app.power_w is None else f"{app.power_w:.1f}",
                                   "按 GPU 占比分摊整卡功耗" if app.power_w is not None else "显卡功耗不可用")
        favs = self.win.amon.cfg.get("favorites", []) or []
        self.btn_fav.setText("已收藏" if exe.lower() in [f.lower() for f in favs] else "收藏")

        self._fill_procs(exe)
        self._fill_series(exe)

    def _fill_procs(self, exe):
        procs = [p for p in self.win.amon.procs() if (p.exe or "").lower() == exe.lower()]
        procs.sort(key=lambda p: -(p.cpu or 0))
        rows = []
        for p in procs:
            rows.append([str(p.pid), str(p.threads), C.fmt_pct(p.cpu), C.fmt_pct(p.gpu),
                         C.fmt_mb(p.vram_mb), C.fmt_mb(p.mem_mb),
                         "无响应" if p.hung else ("受保护" if p.protected else "运行中"),
                         p.title or ""])
        C.update_table(self.table, rows)
        self.proc_hint.setText(f"{len(procs)} 个进程" if procs else "该应用当前未运行，仅显示历史曲线")

    def _fill_series(self, exe):
        rows = self.win.amon.series(exe, self.seconds)
        if not rows:
            self.chart.clear()
            self.chart_mem.clear()
            self.badge_pts.set_kind("idle", "无历史数据")
            return
        step = max(1, len(rows) // 600)
        rows = rows[::step]
        x = [r[0] for r in rows]
        self.chart.push("cpu", x, [r[1] if r[1] is not None else float("nan") for r in rows])
        self.chart.push("gpu", x, [r[3] if r[3] is not None else float("nan") for r in rows])
        mem = [r[2] if r[2] is not None else float("nan") for r in rows]
        vram = [r[4] if r[4] is not None else float("nan") for r in rows]
        known = [v for v in mem + vram if v == v]
        top = max(known) * 1.25 if known else 1024
        self.chart_mem.plot.setYRange(0, max(64, top), padding=0.04)
        self.chart_mem.push("mem", x, mem)
        self.chart_mem.push("vram", x, vram)
        span = x[-1] - x[0] if len(x) > 1 else 0
        self.badge_pts.set_kind("info", f"{len(rows)} 点 / {C.fmt_dur(span)}")

    # ------------------------------------------------------------------ 操作
    def _toggle_fav(self):
        if not self.exe:
            return
        favs = [f for f in (self.win.amon.cfg.get("favorites", []) or [])]
        low = [f.lower() for f in favs]
        if self.exe.lower() in low:
            favs = [f for f in favs if f.lower() != self.exe.lower()]
            msg = "已取消收藏"
        else:
            favs.append(self.exe)
            msg = "已加入收藏（详情页优先展示）"
        self.win.amon.cfg.set("favorites", favs)
        self._refresh()
        self.toast(msg, "ok")

    def _open_location(self):
        if not self.exe:
            return
        ok = procmgr.open_location(self.exe)
        if not ok:
            self.toast("无法定位该文件（可能已卸载或被保护）", "warning")

    def _confirm_kill(self, title, text, detail):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setInformativeText(detail)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText("继续")
        box.button(QMessageBox.StandardButton.No).setText("取消")
        return box.exec() == QMessageBox.StandardButton.Yes

    def _kill_all(self):
        if not self.exe:
            return
        procs = [p for p in self.win.amon.procs() if (p.exe or "").lower() == self.exe.lower()]
        if not procs:
            self.toast("该应用当前没有运行中的进程", "info")
            return
        name = os.path.basename(self.exe)
        if not self._confirm_kill("结束应用", f"即将结束 {name} 的全部 {len(procs)} 个进程",
                                  "未保存的数据会丢失，应用可能立即退出。"):
            return
        if not self._confirm_kill("二次确认", f"确定结束 {name} 吗？",
                                  "这是最后一次确认。系统关键进程与安全软件会受到保护。"):
            return
        ok_n, fail = 0, []
        for p in procs:
            ok, msg = procmgr.kill_process(p.pid, p.name, p.exe)
            if ok:
                ok_n += 1
            else:
                fail.append(msg)
        if ok_n:
            self.toast(f"已结束 {ok_n} 个进程", "ok")
        if fail:
            self.toast(f"部分进程未能结束：{fail[0]}", "warning", 4200)
        QTimer.singleShot(600, self._reload_combo)

    def _kill_selected(self):
        r = self.table.currentRow()
        if r < 0:
            self.toast("请先在表格中选择一个进程", "info")
            return
        item = self.table.item(r, 0)
        if item is None:
            return
        try:
            pid = int(item.text())
        except ValueError:
            return
        proc = next((p for p in self.win.amon.procs() if p.pid == pid), None)
        if proc is None:
            return
        if not self._confirm_kill("结束进程", f"结束 {proc.name}（PID {pid}）？",
                                  "未保存的数据会丢失。"):
            return
        if not self._confirm_kill("二次确认", f"PID {pid} 将被强制结束",
                                  "这是最后一次确认。"):
            return
        ok, msg = procmgr.kill_process(pid, proc.name, proc.exe)
        self.toast("已结束" if ok else msg, "ok" if ok else "warning", 3800)
