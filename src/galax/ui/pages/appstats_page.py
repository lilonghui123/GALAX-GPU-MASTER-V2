"""使用统计：今日 / 本周 / 本月 的应用使用时长、平均占用、分类占比与 CSV 导出"""
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout

from ...core.appmon import classify, stats as stats_mod
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

RANGES = [("今日", "today"), ("本周", "week"), ("本月", "month")]


class AppStatsPage(BasePage):
    SUBTITLE = "按天累计的运行时长与平均占用（30 秒聚合，永久保留在 keep_days 范围内）"

    def build(self):
        self.kind = "today"

        head = QHBoxLayout()
        head.setSpacing(10)
        self.seg = widgets.SegmentedControl([r[0] for r in RANGES], "今日")
        self.seg.setFixedWidth(230)
        self.seg.changed.connect(self._change)
        head.addWidget(self.seg)
        head.addStretch(1)
        self.badge = widgets.Badge("今日", "info")
        head.addWidget(self.badge)
        self.btn_export = widgets.ActionButton("导出 CSV", "Ghost", "download")
        self.btn_export.clicked.connect(self._export)
        head.addWidget(self.btn_export)
        self.btn_refresh = widgets.ActionButton("刷新", "Ghost", "refresh")
        self.btn_refresh.clicked.connect(self._tick)
        head.addWidget(self.btn_refresh)
        self.add(head)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_time = widgets.StatTile("累计运行时长", "", "clock", theme.ACCENT, big=False)
        self.t_apps = widgets.StatTile("使用过的应用", "个", "apps", theme.VIOLET, big=False)
        self.t_down = widgets.StatTile("下载流量", "", "download", theme.OK, big=False)
        self.t_up = widgets.StatTile("上传流量", "", "cloud", theme.WARN, big=False)
        for t in (self.t_time, self.t_apps, self.t_down, self.t_up):
            tiles.addWidget(t, 1)
        self.add(tiles)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.card_cat = widgets.Card("分类使用占比", "按运行时长聚合，分类规则可在「监控设置」调整", icon="pie")
        self.cat_rows = []
        for i in range(7):
            r = C.bar_row(i + 1, "--", "", 0.0, theme.VIOLET)
            self.card_cat.add(r)
            self.cat_rows.append(r)
        self.card_cat.body.addStretch(1)
        row.addWidget(self.card_cat, 2)

        self.card_list = widgets.Card("应用使用明细", "", icon="list")
        self.table = C.make_table(["应用", "时长", "平均 CPU", "平均 GPU", "平均内存", "下载", "上传", "分类"],
                                  [180, 88, 82, 82, 90, 90, 90, None], stretch_col=7, row_h=30)
        self.table.setMinimumHeight(300)
        self.card_list.add(self.table)
        self.hint = C.hint("")
        self.card_list.add(self.hint)
        row.addWidget(self.card_list, 3)
        self.add(row, 1)

        t = QTimer(self)
        t.timeout.connect(self._tick)
        t.start(5000)

    def on_show(self):
        self._tick()

    def _change(self, label):
        self.kind = dict(RANGES)[label]
        self.badge.set_kind("info", label)
        self._tick()

    def _tick(self):
        rows, label = stats_mod.usage_rows(self.kind)
        rows.sort(key=lambda r: -r["seconds"])
        tot = stats_mod.totals(rows)
        self.t_time.set_value(C.fmt_dur_min(tot["seconds"]))
        self.t_apps.set_value(tot["apps"])
        self.t_down.set_value(C.fmt_mb(tot["net_down"] * 1024 if tot["net_down"] else 0))
        self.t_up.set_value(C.fmt_mb(tot["net_up"] * 1024 if tot["net_up"] else 0))

        table_rows, colors = [], {}
        for r in rows[:120]:
            cat = self._category(r["exe"], r["name"])
            table_rows.append([r["name"], C.fmt_dur_min(r["seconds"]), C.fmt_pct(r["cpu"]),
                               C.fmt_pct(r["gpu"]), C.fmt_mb(r["mem"]),
                               C.fmt_mb(r["net_down_mb"] * 1024 if r["net_down_mb"] else 0),
                               C.fmt_mb(r["net_up_mb"] * 1024 if r["net_up_mb"] else 0), cat])
        C.update_table(self.table, table_rows)
        if not rows:
            self.hint.setText("本地历史库还没有该范围的记录。保持程序运行 30 秒以上即可看到第一批数据。")
        else:
            self.hint.setText(f"{label} · 共 {len(rows)} 个应用 · 显示前 {min(120, len(rows))} 个 · "
                              f"数据目录 {self.win.amon.history.root}")

        # 分类占比
        agg = {}
        for r in rows:
            cat = self._category(r["exe"], r["name"])
            agg[cat] = agg.get(cat, 0) + r["seconds"]
        cats = sorted(agg.items(), key=lambda kv: -kv[1])[:7]
        peak = max([v for _c, v in cats], default=0) or 1
        for i, row in enumerate(self.cat_rows):
            if i < len(cats):
                cat, sec = cats[i]
                row.set_data(cat, C.fmt_dur_min(sec), sec / peak, theme.VIOLET)
                row.show()
            else:
                row.hide()

    def _category(self, exe, name):
        try:
            return classify.category_for(exe, name, self.win.amon.cfg)[0]
        except Exception:
            return "其他应用"

    def _export(self):
        date = time.strftime("%Y%m%d")
        default = os.path.join(os.path.expanduser("~"), "Desktop", f"APP使用统计_{date}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "导出使用统计", default, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            n = stats_mod.export_csv(path, self.kind)
        except Exception as e:
            self.toast(f"导出失败：{e}", "danger", 5000)
            return
        self.toast(f"已导出 {n} 条记录到 {os.path.basename(path)}", "ok", 4000)
