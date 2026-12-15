"""APP 排行榜：按 CPU / GPU / 显存 / 内存 / 磁盘 / 网络 排序的 Top 10，以及分类占用"""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QVBoxLayout

from ...core.appmon import stats as stats_mod
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

METRICS = [("CPU 占用", "cpu", "%"), ("GPU 占用", "gpu", "%"), ("显存", "vram", "MB"),
           ("内存", "mem", "MB"), ("磁盘吞吐", "disk", "MB/s"), ("网络流量", "net", "MB/s")]

RANGES = [("实时", "live"), ("今日", "today"), ("本周", "week"), ("本月", "month")]


def _val(obj, key):
    if key == "cpu":
        return obj.cpu
    if key == "gpu":
        return obj.gpu
    if key == "vram":
        return obj.vram_mb
    if key == "mem":
        return obj.mem_mb
    if key == "disk":
        if obj.disk_r is None and obj.disk_w is None:
            return None
        return (obj.disk_r or 0) + (obj.disk_w or 0)
    if key == "net":
        if obj.net_down is None and obj.net_up is None:
            return None
        return (obj.net_down or 0) + (obj.net_up or 0)
    return None


class AppRankPage(BasePage):
    SUBTITLE = "资源占用排行：实时 Top 10，或按今日 / 本周 / 本月累计使用排序"

    def build(self):
        self.metric = "cpu"
        self.range = "live"
        self._last = 0

        head = QHBoxLayout()
        head.setSpacing(10)
        self.seg_range = widgets.SegmentedControl([r[0] for r in RANGES], "实时")
        self.seg_range.setFixedWidth(260)
        self.seg_range.changed.connect(self._change_range)
        head.addWidget(self.seg_range)
        self.seg_metric = widgets.SegmentedControl([m[0] for m in METRICS], "CPU 占用")
        self.seg_metric.setFixedWidth(440)
        self.seg_metric.changed.connect(self._change_metric)
        head.addWidget(self.seg_metric)
        head.addStretch(1)
        self.badge = widgets.Badge("实时", "info")
        head.addWidget(self.badge)
        self.add(head)

        row = QHBoxLayout()
        row.setSpacing(14)

        self.card_rank = widgets.Card("应用排行 Top 10", "点击任意一行进入该应用详情", icon="trophy")
        self.rank_rows = []
        for i in range(10):
            r = C.bar_row(i + 1, "--", "", 0.0, theme.ACCENT)
            r.clicked.connect(self._open)
            self.card_rank.add(r)
            self.rank_rows.append(r)
        self.rank_hint = C.hint("")
        self.card_rank.add(self.rank_hint)
        self.card_rank.body.addStretch(1)
        row.addWidget(self.card_rank, 3)

        self.card_cat = widgets.Card("分类占用", "按应用分类聚合当前指标", icon="pie")
        self.cat_rows = []
        for i in range(6):
            r = C.bar_row(i + 1, "--", "", 0.0, theme.VIOLET)
            self.card_cat.add(r)
            self.cat_rows.append(r)
        self.cat_hint = C.hint("分类来自内置规则（游戏 / 浏览器 / 办公 / 视频 / 音乐 / 下载 / 系统 / 其他），"
                              "可在「监控设置」中为任意 exe 指定分类。")
        self.card_cat.add(self.cat_hint)
        self.card_cat.body.addStretch(1)
        row.addWidget(self.card_cat, 2)
        self.add(row)
        self.layout_.addStretch(1)

        self.win.amon.updated.connect(self._on_update)
        t = QTimer(self)
        t.timeout.connect(self._tick)
        t.start(2000)
        self._tick()

    def _change_range(self, label):
        self.range = dict((n, k) for n, k in RANGES)[label]
        self.badge.set_kind("info" if self.range == "live" else "violet",
                            "实时采样" if self.range == "live" else label + "累计")
        self._tick()

    def _change_metric(self, label):
        self.metric = dict((n, k) for n, k in METRICS)[label]
        self._tick()

    def _on_update(self, p):
        if self.isVisible():
            self._tick()

    def on_show(self):
        self._tick()

    def _open(self, key):
        if not key:
            return
        page = self.win.page("appdetail")
        if page is not None:
            page.select_app(key)
        self.win.goto("appdetail")

    # ------------------------------------------------------------------
    def _collect(self):
        """返回 [(name, exe, value, sub)]，按当前范围与指标"""
        if self.range == "live":
            apps = self.win.amon.apps()
            out = []
            for a in apps:
                v = _val(a, self.metric)
                if v is None:
                    continue
                out.append((a.name, a.exe, v, a.category))
            return out

        rows, _label = stats_mod.usage_rows(self.range)
        out = []
        for r in rows:
            if self.metric in ("cpu", "gpu"):
                v = r[self.metric]
            elif self.metric == "mem":
                v = r["mem"]
            elif self.metric == "net":
                v = r["net_down_mb"] + r["net_up_mb"] if r["net_down_mb"] is not None else None
            else:
                v = None                       # 历史库不保存显存 / 磁盘均值
            if v is None:
                continue
            out.append((r["name"], r["exe"], v, C.fmt_dur_min(r["seconds"])))
        return out

    def _tick(self):
        data = self._collect()
        data.sort(key=lambda x: -x[2])
        top = data[:10]
        unit = dict((k, u) for _n, k, u in METRICS).get(self.metric, "")
        peak = max([x[2] for x in top], default=0) or 1

        for i, row in enumerate(self.rank_rows):
            if i < len(top):
                name, exe, v, sub = top[i]
                if self.metric in ("cpu", "gpu"):
                    text = f"{v:.1f} %"
                elif self.metric in ("vram", "mem"):
                    text = C.fmt_mb(v)
                else:
                    text = C.fmt_rate(v)
                color = theme.DANGER if self.metric == "cpu" and v >= 70 else (
                    theme.WARN if self.metric in ("gpu", "cpu") and v >= 50 else theme.ACCENT)
                row.set_data(name, text, v / peak, color)
                row.key = exe
                row.show()
            else:
                row.hide()

        if self.range == "live":
            self.rank_hint.setText(f"共 {len(data)} 个应用有该指标的实时数据 · 每秒刷新 · "
                                   "受保护进程或未使用 GPU 的应用不计入排行")
        elif self.metric in ("vram", "disk"):
            self.rank_hint.setText("历史库只保存 CPU / 内存 / GPU / 网络 的 30 秒均值，显存与磁盘排行请切到「实时」")
        else:
            self.rank_hint.setText(f"共 {len(data)} 个应用 · 数据来源：本地历史库（30 秒聚合）")

        # 分类聚合
        agg = {}
        for name, exe, v, sub in data:
            cat = sub if self.range == "live" else self._category_of(exe, name)
            agg[cat] = agg.get(cat, 0) + v
        cats = sorted(agg.items(), key=lambda kv: -kv[1])[:6]
        cpeak = max([v for _c, v in cats], default=0) or 1
        for i, row in enumerate(self.cat_rows):
            if i < len(cats):
                cat, v = cats[i]
                if self.metric in ("cpu", "gpu"):
                    text = f"{v:.1f} %"
                elif self.metric in ("vram", "mem"):
                    text = C.fmt_mb(v)
                else:
                    text = C.fmt_rate(v)
                row.set_data(cat, text, v / cpeak, theme.VIOLET)
                row.show()
            else:
                row.hide()

    def _category_of(self, exe, name):
        from ...core.appmon import classify
        try:
            return classify.category_for(exe, name, self.win.amon.cfg)[0]
        except Exception:
            return "其他应用"
