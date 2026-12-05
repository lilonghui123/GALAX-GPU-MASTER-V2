"""性能监控页：实时曲线、历史统计、数据导出"""
import datetime
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QTableWidget, QTableWidgetItem, QWidget)

from ...core import logbook, monitor as monitor_mod
from .. import theme, widgets
from .base import BasePage


class MonitorPage(BasePage):
    SUBTITLE = "GPU 温度、频率、占用、功耗、风扇与电压的实时采集（NVML / NVAPI，1 秒采样）"

    def build(self):
        self.paused = False
        self._metric_row = {}
        self.add(self._toolbar())
        self.add(self._tiles())

        grid = QGridLayout()
        grid.setSpacing(12)
        self.chart_main = widgets.LineChart(
            [("temp", "温度 °C"), ("gpu_util", "使用率 %"), ("vram_pct", "显存占用 %")],
            y_range=(0, 100), show_legend=True)
        c1 = widgets.Card("温度 · 使用率 · 显存占用", "最近 5 分钟", "chart")
        c1.add(self.chart_main, 1)
        grid.addWidget(c1, 0, 0)

        self.chart_clock = widgets.LineChart([("clock_core", "核心频率 MHz")], show_legend=True)
        c2 = widgets.Card("核心频率", "MHz · 实时", "gauge")
        c2.add(self.chart_clock, 1)
        grid.addWidget(c2, 0, 1)

        self.chart_power = widgets.LineChart([("power", "功耗 W")], show_legend=True)
        c3 = widgets.Card("GPU 功耗", "W · 实时", "power")
        c3.add(self.chart_power, 1)
        grid.addWidget(c3, 1, 0)

        self.chart_fan = widgets.LineChart([("fan", "风扇 %")], y_range=(0, 100), show_legend=True)
        c4 = widgets.Card("风扇转速", "% · 实时", "fan")
        c4.add(self.chart_fan, 1)
        grid.addWidget(c4, 1, 1)

        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.add(grid)

        self.add(self._stats_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 工具条
    def _toolbar(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.live_dot = widgets.LiveDot(theme.ACCENT, 7)
        lay.addWidget(self.live_dot)
        self.state_label = QLabel("实时采集中 · 每秒 1 次")
        self.state_label.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
        lay.addWidget(self.state_label)
        lay.addStretch(1)

        self.btn_pause = widgets.ActionButton("暂停采集", "Ghost", "power")
        self.btn_pause.clicked.connect(self._toggle_pause)
        lay.addWidget(self.btn_pause)

        btn_export = widgets.ActionButton("导出数据", "Primary", "save")
        btn_export.clicked.connect(self._export)
        lay.addWidget(btn_export)
        return w

    def _tiles(self):
        grid = QGridLayout()
        grid.setSpacing(12)
        defs = [
            ("temp", "GPU 温度", "°C", "bell", theme.OK, 100),
            ("gpu_util", "GPU 使用率", "%", "cpu", theme.ACCENT, 100),
            ("vram_pct", "显存占用", "%", "chip", theme.VIOLET, 100),
            ("clock_core", "核心频率", "MHz", "gauge", theme.ACCENT, None),
            ("clock_mem", "显存频率", "MHz", "gauge", theme.VIOLET, None),
            ("power", "GPU 功耗", "W", "power", theme.WARN, None),
            ("fan", "风扇转速", "%", "fan", theme.OK, 100),
            ("voltage", "GPU 电压", "V", "bell", theme.MUTED, None),
        ]
        for i, (key, title, unit, icon, color, lo) in enumerate(defs):
            tile = widgets.StatTile(title, unit, icon, color, big=False)
            if lo is not None:
                tile.add_meter(color)
            else:
                tile.add_spark(color, 26)
            grid.addWidget(tile, 0, i)
            grid.setColumnStretch(i, 1)
            self._metric_row[key] = tile
        return grid

    # ---------------------------------------------------------------- 统计
    def _stats_card(self):
        card = widgets.Card("历史统计（本次运行）", "采样点来自真实硬件读数，未做插值或平滑", "chart")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["指标", "当前", "最低", "最高", "平均值"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFixedHeight(8 * 32 + 40)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setStyleSheet(f"""
            QTableWidget {{ background:transparent; border:none; color:{theme.TEXT_DIM};
                            font-size:12px; }}
            QHeaderView::section {{ background:transparent; color:{theme.MUTED};
                            border:none; border-bottom:1px solid {theme.BORDER};
                            padding:6px 8px; font-size:11px; }}
            QTableWidget::item {{ border-bottom:1px solid {theme.ROW_LINE}; padding:4px 8px; }}
            QTableWidget::item:selected {{ background:rgba(37,208,240,0.10); color:{theme.TEXT}; }}
        """)
        rows = monitor_mod.METRIC_DEFS
        self.table.setRowCount(len(rows))
        for r, (key, label, unit) in enumerate(rows):
            for c, txt in enumerate([f"{label}（{unit}）", "--", "--", "--", "--"]):
                it = QTableWidgetItem(txt)
                if c == 0:
                    it.setForeground(Qt.GlobalColor.gray)
                else:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    f = it.font()
                    f.setFamily("Consolas")
                    it.setFont(f)
                self.table.setItem(r, c, it)
        card.add(self.table)
        return card

    # ---------------------------------------------------------------- 交互
    def _toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self.monitor.stop()
            self.btn_pause.setText("继续采集")
            self.state_label.setText("已暂停采集（曲线保持当前数据）")
            self.live_dot.set_color(theme.WARN)
        else:
            self.monitor.start()
            self.btn_pause.setText("暂停采集")
            self.state_label.setText("实时采集中 · 每秒 1 次")
            self.live_dot.set_color(theme.ACCENT)

    def _export(self):
        base = self.cfg.get("last_export_dir") or os.path.expanduser("~")
        default = os.path.join(base, f"galax_monitor_{datetime.datetime.now():%Y%m%d_%H%M%S}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "导出监控数据", default, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            rows = self.monitor.export_csv(path)
            self.cfg.set("last_export_dir", os.path.dirname(path))
            logbook.event("monitor", f"导出监控数据 {rows} 行", detail=path)
            self.toast(f"已导出 {rows} 行监控数据", "ok")
        except Exception as e:
            self.toast(f"导出失败：{e}", "danger")

    # ---------------------------------------------------------------- 刷新
    def on_show(self):
        self._redraw()

    def on_sample(self, s):
        if self.paused:
            return
        self._update_tiles(s)
        self._redraw()
        self._update_stats()

    def _update_tiles(self, s):
        t = s.get("temp")
        if t is not None:
            color = theme.OK if t < 70 else theme.WARN if t < 83 else theme.DANGER
            tile = self._metric_row["temp"]
            tile.set_value(t, color=color)
            tile.meter.set_value(min(100, t))
            tile.meter.set_color(color)

        for key in ("gpu_util", "vram_pct", "fan"):
            v = s.get(key)
            tile = self._metric_row[key]
            if v is None:
                tile.set_value("--", sub="硬件不提供")
                continue
            tile.set_value(f"{v:.0f}")
            tile.meter.set_value(v)

        for key, digits in (("clock_core", 0), ("clock_mem", 0), ("power", 1), ("voltage", 3)):
            v = s.get(key)
            tile = self._metric_row[key]
            if v is None:
                tile.set_value("--", sub="硬件未提供")
            else:
                tile.set_value(f"{v:.{digits}f}")
                if hasattr(tile, "spark"):
                    tile.spark.push(v)

    def _redraw(self):
        times = self.monitor.time_axis()
        if len(times) < 2:
            return
        t0 = times[0]
        x = [t - t0 for t in times]
        for key in self.chart_main.curves:
            self.chart_main.push(key, x, self.monitor.series(key))
        self.chart_clock.push("clock_core", x, self.monitor.series("clock_core"))
        self.chart_power.push("power", x, self.monitor.series("power"))
        self.chart_fan.push("fan", x, self.monitor.series("fan"))

    def _update_stats(self):
        stats = self.monitor.stats()
        for r, (key, label, unit) in enumerate(monitor_mod.METRIC_DEFS):
            st = stats.get(key)
            if not st:
                vals = ["--"] * 4
            else:
                d = 3 if key == "voltage" else (0 if key in ("clock_core", "clock_mem") else 1)
                vals = [f"{st['last']:.{d}f}", f"{st['min']:.{d}f}",
                        f"{st['max']:.{d}f}", f"{st['avg']:.{d}f}"]
            for c, txt in enumerate(vals, start=1):
                self.table.item(r, c).setText(txt)
