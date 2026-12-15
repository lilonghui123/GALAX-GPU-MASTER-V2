"""进程管理：进程明细 / 父子进程 / 签名 / 安全结束进程，以及开机启动项管理"""
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLabel, QMessageBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...core.appmon import procmgr, winproc
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage


class AppProcPage(BasePage):
    SUBTITLE = "进程明细与开机启动项：结束进程需两次确认，系统关键进程强制保护"

    def build(self):
        self.tab = "proc"
        self._sig_cache = {}
        self._sel_pid = None
        self._startup_rows = []
        self._startup_loaded = 0
        self._last_tick = 0

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.seg = widgets.SegmentedControl(["进程列表", "开机启动项"], "进程列表")
        self.seg.setFixedWidth(240)
        self.seg.changed.connect(self._switch_tab)
        bar.addWidget(self.seg)
        bar.addStretch(1)
        self.badge = widgets.Badge("-- 个进程", "idle")
        bar.addWidget(self.badge)
        self.add(bar)

        self.stack = QStackedWidget()
        self.add(self.stack, 1)
        self.stack.addWidget(self._build_proc_tab())
        self.stack.addWidget(self._build_startup_tab())

        self.win.amon.updated.connect(self._on_update)
        t = QTimer(self)
        t.timeout.connect(self._tick)
        t.start(2000)

    # ------------------------------------------------------------------ 进程
    def _build_proc_tab(self):
        host = QWidget()
        lay = QHBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        self.card_list = widgets.Card("运行中的进程", "数据来自 Toolhelp 快照，受保护进程部分字段为 N/A", icon="list")
        tools = QHBoxLayout()
        self.lbl_sel = C.hint("未选择进程")
        tools.addWidget(self.lbl_sel, 1)
        self.btn_end = widgets.ActionButton("结束进程", "Danger", "stop")
        self.btn_end.clicked.connect(self._kill)
        self.btn_end.setEnabled(False)
        tools.addWidget(self.btn_end)
        self.btn_loc = widgets.ActionButton("打开位置", "Ghost", "folder")
        self.btn_loc.clicked.connect(self._open_location)
        self.btn_loc.setEnabled(False)
        tools.addWidget(self.btn_loc)
        self.card_list.add(tools)
        self.table = C.make_table(["进程", "PID", "CPU", "内存", "GPU", "显存", "线程", "状态"],
                                  [196, 58, 64, 86, 60, 86, 50, 76], stretch_col=0, row_h=29)
        self.table.setMinimumHeight(420)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.card_list.add(self.table)
        lay.addWidget(self.card_list, 3)

        self.card_info = widgets.Card("进程详情", "选择左侧进程后可查看签名与父子关系", icon="shield")
        self.info = C.InfoGrid([
            ("name", "进程名"), ("pid", "PID / 父 PID"), ("path", "完整路径"),
            ("pub", "发布者"), ("sig", "数字签名"), ("cmd", "命令行"),
            ("threads", "线程数"), ("started", "启动时间"), ("children", "子进程"),
        ])
        self.card_info.add(self.info)
        self.card_info.body.addStretch(1)
        self.card_info.add(C.hint("签名验证使用 WinVerifyTrust（仅本地缓存，不联网），"
                                  "受保护进程的路径与签名可能读不到。"))
        lay.addWidget(self.card_info, 2)
        return host

    def _on_select(self):
        r = self.table.currentRow()
        if r < 0:
            self._sel_pid = None
            return
        try:
            self._sel_pid = int(self.table.item(r, 1).text())
        except Exception:
            self._sel_pid = None
            return
        self._show_detail(self._sel_pid)

    def _show_detail(self, pid):
        proc = next((p for p in self.win.amon.procs() if p.pid == pid), None)
        if proc is None:
            return
        self.lbl_sel.setText(f"已选择：{proc.name}（PID {pid}）")
        self.info.set("name", proc.name)
        self.info.set("pid", f"{pid} / {proc.ppid}", mono=True)
        self.info.set("path", proc.exe or "N/A")
        if proc.exe not in self._sig_cache:
            self._sig_cache[proc.exe] = winproc.verify_signature(proc.exe)
        status, publisher = self._sig_cache[proc.exe]
        self.info.set("pub", publisher or "未知")
        self.info.set("sig", status, theme.OK if status == "已验证" else theme.WARN)
        cmd = winproc.command_line(pid) or "N/A（受保护或权限不足）"
        self.info.set("cmd", cmd if len(cmd) < 300 else cmd[:298] + "…")
        self.info.set("threads", proc.threads, mono=True)
        self.info.set("started", C.fmt_time(proc.created) if proc.created else "N/A", mono=True)
        kids = [p.name for p in self.win.amon.procs() if p.ppid == pid]
        self.info.set("children", f"{len(kids)} 个 · " + "、".join(kids[:4]) if kids else "无")
        allowed, reason = procmgr.check_kill(pid, proc.name, proc.exe)
        self.btn_end.setEnabled(allowed)
        self.btn_end.setToolTip(reason or "需要两次确认")
        self.btn_loc.setEnabled(bool(proc.exe))

    # ------------------------------------------------------------------ 启动项
    def _build_startup_tab(self):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.card_start = widgets.Card("开机启动项", "注册表 Run 项通过 StartupApproved 启停，启动文件夹项移动到 GALAX-Disabled", icon="bolt")
        tools = QHBoxLayout()
        self.lbl_start = C.hint("读取中…")
        tools.addWidget(self.lbl_start, 1)
        self.btn_reload = widgets.ActionButton("重新扫描", "Ghost", "refresh")
        self.btn_reload.clicked.connect(lambda: self._load_startup(force=True))
        tools.addWidget(self.btn_reload)
        self.btn_toggle = widgets.ActionButton("启用 / 禁用", "Ghost", "power")
        self.btn_toggle.clicked.connect(self._toggle_startup)
        tools.addWidget(self.btn_toggle)
        self.btn_start_loc = widgets.ActionButton("打开位置", "Ghost", "folder")
        self.btn_start_loc.clicked.connect(self._open_startup)
        tools.addWidget(self.btn_start_loc)
        self.card_start.add(tools)
        self.table_start = C.make_table(["名称", "来源", "范围", "状态", "命令"],
                                        [180, 96, 76, 70, None], stretch_col=4, row_h=30)
        self.table_start.setMinimumHeight(420)
        self.card_start.add(self.table_start)
        self.card_start.add(C.hint("部分系统级启动项需要管理员权限才能禁用；禁用只影响下次开机，不会删除条目。"))
        lay.addWidget(self.card_start, 1)
        return host

    def _load_startup(self, force=False):
        now = time.time()
        if not force and now - self._startup_loaded < 20:
            return
        self._startup_loaded = now
        try:
            items = procmgr.startup_items()
        except Exception as e:
            self.lbl_start.setText(f"读取启动项失败：{e}")
            return
        self._startup_rows = items
        rows = []
        for it in items:
            cmd = it.get("command", "")
            rows.append([it.get("name", ""), it.get("source", ""), it.get("scope", ""),
                         "已启用" if it.get("enabled") else "已禁用",
                         cmd if len(cmd) < 90 else cmd[:88] + "…"])
        colors = {}
        for i, it in enumerate(items):
            colors[i] = {3: theme.OK if it.get("enabled") else theme.MUTED}
        C.update_table(self.table_start, rows, lambda i: colors.get(i, {}))
        on = sum(1 for it in items if it.get("enabled"))
        self.lbl_start.setText(f"共 {len(items)} 项，已启用 {on} 项 · 上次扫描 {time.strftime('%H:%M:%S')}")

    def _toggle_startup(self):
        r = self.table_start.currentRow()
        if r < 0 or r >= len(self._startup_rows):
            self.toast("请先选择一个启动项", "info")
            return
        it = self._startup_rows[r]
        target = not it.get("enabled")
        ok, msg = procmgr.set_startup_enabled(it, target)
        if ok:
            self.toast(f"{it.get('name')} 已{'启用' if target else '禁用'}", "ok")
            self._load_startup(force=True)
        else:
            self.toast(msg, "warning", 4200)

    def _open_startup(self):
        r = self.table_start.currentRow()
        if r < 0 or r >= len(self._startup_rows):
            return
        cmd = self._startup_rows[r].get("command", "")
        path = cmd.split('"')[1] if cmd.startswith('"') and '"' in cmd[1:] else cmd.split(" ")[0]
        if not procmgr.open_location(path):
            self.toast("无法定位该启动项文件", "warning")

    # ------------------------------------------------------------------ 动作
    def _switch_tab(self, label):
        self.tab = "start" if label == "开机启动项" else "proc"
        self.stack.setCurrentIndex(1 if self.tab == "start" else 0)
        if self.tab == "start":
            self._load_startup()
        else:
            self._tick()

    def _open_location(self):
        if self._sel_pid is None:
            return
        proc = next((p for p in self.win.amon.procs() if p.pid == self._sel_pid), None)
        if proc and proc.exe:
            if not procmgr.open_location(proc.exe):
                self.toast("无法定位该文件", "warning")

    def _confirm(self, text, detail):
        box = QMessageBox(self)
        box.setWindowTitle("确认结束进程")
        box.setText(text)
        box.setInformativeText(detail)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText("继续")
        box.button(QMessageBox.StandardButton.No).setText("取消")
        return box.exec() == QMessageBox.StandardButton.Yes

    def _kill(self):
        pid = self._sel_pid
        if pid is None:
            self.toast("请先选择一个进程", "info")
            return
        proc = next((p for p in self.win.amon.procs() if p.pid == pid), None)
        if proc is None:
            return
        allowed, reason = procmgr.check_kill(pid, proc.name, proc.exe)
        if not allowed:
            self.toast(reason, "warning", 4200)
            return
        kids = [p for p in self.win.amon.procs() if p.ppid == pid]
        extra = f"，同时结束 {len(kids)} 个子进程" if kids else ""
        if not self._confirm(f"结束 {proc.name}（PID {pid}）{extra}？", "未保存的数据会丢失。"):
            return
        if not self._confirm("二次确认", "这是最后一次确认，进程将被强制结束。"):
            return
        ok, msg = procmgr.kill_process(pid, proc.name, proc.exe)
        self.toast("已结束" if ok else msg, "ok" if ok else "warning", 4000)
        QTimer.singleShot(500, self._tick)

    # ------------------------------------------------------------------ 刷新
    def on_show(self):
        self._tick()
        if self.tab == "start":
            self._load_startup()

    def _on_update(self, p):
        if self.isVisible() and time.time() - self._last_tick >= 1.5:
            self._tick()

    def _tick(self):
        self._last_tick = time.time()
        procs = sorted(self.win.amon.procs(), key=lambda p: -(p.cpu or 0))[:120]
        rows = []
        for p in procs:
            rows.append([p.name, str(p.pid), C.fmt_pct(p.cpu), C.fmt_mb(p.mem_mb),
                         C.fmt_pct(p.gpu), C.fmt_mb(p.vram_mb), str(p.threads),
                         "无响应" if p.hung else ("受保护" if p.protected else "运行中")])
        C.update_table(self.table, rows)
        self.badge.set_kind("info", f"{len(self.win.amon.procs())} 个进程")
        if self._sel_pid is not None:
            self._show_detail(self._sel_pid)
