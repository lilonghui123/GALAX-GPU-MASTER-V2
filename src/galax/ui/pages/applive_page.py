"""实时监控：所有应用/进程的 CPU、GPU、显存、内存、磁盘、网络与运行时长"""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

from ...core import privilege
from ...core.appmon import classify
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

SORTS = [("CPU 占用", "cpu"), ("GPU 占用", "gpu"), ("显存", "vram"), ("内存", "mem"),
         ("磁盘读写", "disk"), ("网络", "net"), ("运行时长", "uptime"), ("名称", "name")]

APP_COLUMNS = ["应用", "分类", "CPU", "GPU", "显存", "内存", "磁盘读/写", "网络↑/↓",
               "进程", "运行时长", "状态", "窗口标题"]
APP_WIDTHS = [360, 104, 88, 88, 104, 104, 168, 144, 66, 104, 92, None]

PROC_COLUMNS = ["进程", "PID", "CPU", "GPU", "显存", "内存", "磁盘读/写", "网络↑/↓",
                "线程", "运行时长", "状态", "窗口标题"]
PROC_WIDTHS = [340, 76, 88, 88, 104, 104, 168, 144, 60, 104, 92, None]


class AppLivePage(BasePage):
    SUBTITLE = "逐应用 / 逐进程的资源占用（每秒刷新，数据来自 Windows 原生接口）"

    def build(self):
        self.view = "app"
        self.sort_key = "cpu"
        self._last_ms = 0
        self._rows = []
        self._filter = ""

        self.add(self.title_block(
            "应用程序资源实时监控",
            "CPU / GPU / 显存 / 内存 / 磁盘 / 网络 / 运行时长，全部为真实采样值",
            actions=None))

        # ---------------------------------------------------------- 总览
        row = QHBoxLayout()
        row.setSpacing(12)
        self.tile_cpu = widgets.StatTile("CPU 总占用", "%", "cpu", theme.ACCENT, big=False)
        self.tile_gpu = widgets.StatTile("GPU 使用率", "%", "chip", theme.VIOLET, big=False)
        self.tile_vram = widgets.StatTile("显存占用", "", "layers", theme.OK, big=False)
        self.tile_apps = widgets.StatTile("活跃应用", "个", "apps", theme.WARN, big=False)
        self.m_cpu = self.tile_cpu.add_meter()
        self.m_gpu = self.tile_gpu.add_meter()
        self.m_vram = self.tile_vram.add_meter()
        for t, s in ((self.tile_cpu, 1), (self.tile_gpu, 1), (self.tile_vram, 1), (self.tile_apps, 1)):
            row.addWidget(t, s)
        self.add(row)

        # ---------------------------------------------------------- 工具条
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.seg = widgets.SegmentedControl(["应用视图", "进程视图"], "应用视图")
        self.seg.setFixedWidth(190)
        self.seg.changed.connect(self._switch_view)
        bar.addWidget(self.seg)

        self.sort = QComboBox()
        self.sort.addItems([s[0] for s in SORTS])
        self.sort.setFixedWidth(126)
        self.sort.currentIndexChanged.connect(self._change_sort)
        bar.addWidget(QLabel("排序"))
        bar.addWidget(self.sort)

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索应用名 / 可执行文件 / PID")
        self.search.setFixedWidth(230)
        self.search.textChanged.connect(self._on_search)
        bar.addWidget(self.search)
        bar.addStretch(1)

        self.badge_took = widgets.Badge("-- ms", "idle")
        self.badge_perm = widgets.Badge("标准权限", "idle")
        bar.addWidget(self.badge_took)
        bar.addWidget(self.badge_perm)
        self.add(bar)

        # ---------------------------------------------------------- 表格
        self.table = C.make_table(APP_COLUMNS, APP_WIDTHS, stretch_col=11, row_h=32)
        self.table.setMinimumHeight(360)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.doubleClicked.connect(self._open_detail)
        self.add(self.table, 1)

        # ---------------------------------------------------------- 底部说明
        foot = QHBoxLayout()
        self.hint = C.hint("")
        foot.addWidget(self.hint, 1)
        self.net_reason = QLabel("")
        self.net_reason.setStyleSheet(f"color:{theme.WARN}; font-size:11px;")
        foot.addWidget(self.net_reason)
        self.btn_admin = widgets.ActionButton("以管理员身份重启", "Ghost", "shield")
        self.btn_admin.clicked.connect(self._relaunch_admin)
        self.btn_admin.hide()
        foot.addWidget(self.btn_admin)
        self.add(foot)

        self.win.amon.updated.connect(self._on_update)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._tick()

    # -------------------------------------------------------------- 交互
    def _apply_columns(self, headers, widths):
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        hh = self.table.horizontalHeader()
        for i, w in enumerate(widths):
            if w is None:
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
            else:
                self.table.setColumnWidth(i, w)
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)

    def _switch_view(self, label):
        self.view = "proc" if label == "进程视图" else "app"
        if self.view == "proc":
            self._apply_columns(PROC_COLUMNS, PROC_WIDTHS)
        else:
            self._apply_columns(APP_COLUMNS, APP_WIDTHS)
        self._tick()

    def _change_sort(self, idx):
        self.sort_key = SORTS[idx][1]
        self._tick()

    def _on_search(self, text):
        self._filter = (text or "").strip().lower()
        self._tick()

    def _on_select(self):
        pass

    def _open_detail(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self._rows):
            return
        exe = self._rows[r].get("exe")
        if not exe:
            return
        page = self.win.page("appdetail")
        if page is not None:
            page.select_app(exe)
        self.win.goto("appdetail")

    def _relaunch_admin(self):
        ok, msg = privilege.relaunch_as_admin()
        if not ok:
            self.toast(msg, "warning", 4200)

    # -------------------------------------------------------------- 数据
    def on_show(self):
        self._tick()

    def _tick(self):
        p = self.win.amon.latest
        apps = self.win.amon.apps()
        procs = self.win.amon.procs()
        if not p:
            self.hint.setText("正在启动采集线程…")
            return

        self.badge_took.set_kind("info", f"采样 {p.get('took_ms', 0):.0f} ms")
        self.badge_perm.set_kind("ok" if privilege.is_admin() else "idle",
                                 "管理员权限" if privilege.is_admin() else "标准权限")

        # 总览
        cpu_sum = min(100.0, sum(a.cpu or 0 for a in apps))
        gpu_use = None
        s = self.win.last_sample or {}
        if s.get("gpu_util") is not None:
            gpu_use = float(s["gpu_util"])
        elif apps:
            gpu_use = min(100.0, sum(a.gpu or 0 for a in apps))
        self.tile_cpu.set_value(f"{cpu_sum:.0f}")
        self.m_cpu.set_value(cpu_sum)
        self.tile_gpu.set_value("--" if gpu_use is None else f"{gpu_use:.0f}")
        self.m_gpu.set_value(gpu_use or 0)
        total = p.get("vram_total")
        used = p.get("vram_used")
        if total and used:
            pct = used / total * 100
            self.tile_vram.set_value(f"{used / 1024:.1f}/{total / 1024:.1f} GB",
                                     f"{pct:.0f}% 已使用")
            self.m_vram.set_value(pct)
        else:
            self.tile_vram.set_value("N/A", "未读取到显存信息")
            self.m_vram.set_value(0)
        self.tile_apps.set_value(len(apps), f"{len(procs)} 个进程")

        # 表格
        self._rows = []
        if self.view == "app":
            self._fill_apps(apps)
        else:
            self._fill_procs(procs)

        if p.get("net_ok"):
            self.net_reason.setText("")
            self.btn_admin.hide()
        else:
            self.net_reason.setText(p.get("net_reason") or "按进程网络不可用")
            self.btn_admin.setVisible(not privilege.is_admin())

    def _key(self, obj):
        k = self.sort_key
        if k == "name":
            return -(obj.name or "").lower().__len__()
        if k == "disk":
            return -((obj.disk_r or 0) + (obj.disk_w or 0))
        if k == "net":
            return -((obj.net_down or 0) + (obj.net_up or 0))
        if k == "uptime":
            return -(obj.uptime or 0)
        if k == "mem":
            return -(obj.mem_mb or 0)
        if k == "vram":
            return -(obj.vram_mb or 0)
        if k == "gpu":
            return -(obj.gpu or 0)
        return -(obj.cpu or 0)

    def _fill_apps(self, apps):
        items = apps
        if self.cfg.get("hide_system", False):
            items = [a for a in items if a.category != "系统程序"]
        if self._filter:
            f = self._filter
            items = [a for a in items if f in (a.name or "").lower()
                     or f in (a.exe or "").lower()
                     or any(str(pid) == f for pid in a.pids)]
        items = sorted(items, key=self._key)[:80]
        rows, colors = [], {}
        for a in items:
            rows.append([a.name, a.category, C.fmt_pct(a.cpu), C.fmt_pct(a.gpu),
                         C.fmt_mb(a.vram_mb), C.fmt_mb(a.mem_mb),
                         C.fmt_rw(a.disk_r, a.disk_w), C.fmt_rw(a.net_down, a.net_up),
                         f"{a.count}", C.fmt_dur(a.uptime),
                         "无响应" if a.hung else ("受保护" if a.protected else "运行中"),
                         a.title or "—"])
            self._rows.append({"exe": a.exe, "pids": a.pids})
            colors[len(rows) - 1] = {
                2: theme.DANGER if (a.cpu or 0) >= 70 else theme.TEXT_DIM,
                3: theme.WARN if (a.gpu or 0) >= 70 else theme.TEXT_DIM,
                10: theme.DANGER if a.hung else theme.MUTED,
                11: theme.MUTED,
            }
        C.update_table(self.table, rows, lambda i: colors.get(i, {}))
        sort_name = dict((k, n) for n, k in SORTS).get(self.sort_key, "CPU 占用")
        self.hint.setText(f"显示 {len(rows)} / {len(apps)} 个应用 · 按{sort_name}排序 · "
                          "双击任意一行查看单应用详情")

    def _align_status(self):
        """状态列占满余量时，文本靠右贴边，避免出现大片"空栏"观感"""
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 10)
            if it is not None:
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def _fill_procs(self, procs):
        items = procs
        if self._filter:
            f = self._filter
            items = [p for p in items if f in (p.name or "").lower()
                     or f in (p.exe or "").lower() or str(p.pid) == f]
        items = sorted(items, key=self._key)[:120]
        rows, colors = [], {}
        for p in items:
            rows.append([p.name, str(p.pid), C.fmt_pct(p.cpu), C.fmt_pct(p.gpu),
                         C.fmt_mb(p.vram_mb), C.fmt_mb(p.mem_mb),
                         C.fmt_rw(p.disk_r, p.disk_w), C.fmt_rw(p.net_down, p.net_up),
                         str(p.threads), C.fmt_dur(time.time() - p.created if p.created else None),
                         "无响应" if p.hung else ("受保护" if p.protected else "运行中"),
                         p.title or "—"])
            self._rows.append({"exe": p.exe, "pid": p.pid})
            colors[len(rows) - 1] = {10: theme.DANGER if p.hung else theme.MUTED,
                                     11: theme.MUTED}
        C.update_table(self.table, rows, lambda i: colors.get(i, {}))
        self.hint.setText(f"显示 {len(rows)} / {len(procs)} 个进程 · 受保护的系统进程部分字段显示 N/A")

    def _on_update(self, p):
        # 信号来自采集线程回调，仅在页面可见时刷新（1 秒节流，避免与定时器重复）
        if self.isVisible() and time.time() - self._last_ms >= 0.8:
            self._last_ms = time.time()
            self._tick()
