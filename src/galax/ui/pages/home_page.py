"""首页：显卡总览"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from ...core import logbook
from ...version import APP_VERSION
from .. import theme, widgets
from .base import BasePage


class HomePage(BasePage):
    SUBTITLE = "实时状态总览 · 数据每 1 秒刷新"

    def build(self):
        i = self.identity
        self.add(self._hero())
        self.add(self._tiles())
        self.add(self._bottom())
        self.layout_.addStretch(1)

        if not i.nvml.ready:
            warn = widgets.Card()
            lab = QLabel(f"⚠  {i.nvml.error or '未检测到 NVIDIA 显卡'}\n"
                         "界面将保持可用，但所有实时指标显示为不可用，不做任何数据模拟。")
            lab.setStyleSheet(f"color:{theme.WARN}; font-size:12.5px;")
            lab.setWordWrap(True)
            warn.add(lab)
            self.layout_.insertWidget(1, warn)

    # ---------------------------------------------------------------- 首屏
    def _hero(self):
        i = self.identity
        card = widgets.Card(padding=20)
        lay = QHBoxLayout()
        lay.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(8)
        badges = QHBoxLayout()
        badges.setSpacing(7)
        if i.is_galax:
            badges.addWidget(widgets.Badge("影驰 GALAX", "violet"))
        else:
            badges.addWidget(widgets.Badge("非影驰显卡", "idle"))
        if i.vram_type:
            badges.addWidget(widgets.Badge(f"{i.vram_type} · {i.vram_mb // 1024 if i.vram_mb else '--'} GB", "info"))
        if i.driver_nv:
            badges.addWidget(widgets.Badge(f"驱动 {i.driver_nv}", "ok"))
        badges.addStretch(1)
        left.addLayout(badges)

        name = QLabel(i.gpu_name.replace("NVIDIA ", ""))
        f = QFont("Microsoft YaHei UI", 21)
        f.setWeight(QFont.Weight.Bold)
        name.setFont(f)
        name.setStyleSheet(f"color:{theme.TEXT};")
        left.addWidget(name)

        meta = []
        if i.pcie_gen:
            meta.append(f"PCIe {i.pcie_gen}.0 ×{i.pcie_width}")
        if i.vbios:
            meta.append(f"VBIOS {i.vbios}")
        if i.bandwidth:
            meta.append(f"{i.bus_width}-bit · {i.bandwidth:g} GB/s")
        sub = QLabel("   ·   ".join(meta))
        sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px; font-family:Consolas;")
        left.addWidget(sub)

        left.addSpacing(6)
        btns = QHBoxLayout()
        btns.setSpacing(9)
        b1 = widgets.ActionButton("检查驱动更新", "Primary", "download")
        b1.clicked.connect(lambda: self.win.goto("driver"))
        b2 = widgets.ActionButton("性能监控", "Ghost", "chart")
        b2.clicked.connect(lambda: self.win.goto("monitor"))
        b3 = widgets.ActionButton("超频调节", "Ghost", "gauge")
        b3.clicked.connect(lambda: self.win.goto("tuning"))
        for b in (b1, b2, b3):
            btns.addWidget(b)
        btns.addStretch(1)
        left.addLayout(btns)
        left.addStretch(1)

        lay.addLayout(left, 1)

        # 右侧仪表
        self.g_temp = widgets.Gauge(0, 100, "GPU 温度 °C", theme.ACCENT, thickness=8)
        self.g_power = widgets.Gauge(0, max(20, int(i.cap.power_max or 200)), "GPU 功耗 W",
                                     theme.VIOLET, thickness=8)
        for g in (self.g_temp, self.g_power):
            g.setFixedSize(112, 112)
            lay.addWidget(g, 0, Qt.AlignmentFlag.AlignVCenter)
        card.body.addLayout(lay)
        card.setFixedHeight(176)
        return card

    # ---------------------------------------------------------------- 指标
    def _tiles(self):
        i = self.identity
        self.t_util = widgets.StatTile("GPU 使用率", "%", "gauge", theme.ACCENT)
        self.t_util.add_spark(theme.ACCENT, 26)

        self.t_vram = widgets.StatTile("显存占用", "GB", "chip", theme.VIOLET)
        self.t_vram.add_meter(theme.VIOLET)

        self.t_core = widgets.StatTile("核心频率", "MHz", "chip", theme.OK)
        self.t_core.add_spark(theme.OK, 26)

        self.t_mem = widgets.StatTile("显存频率", "MHz", "chip", theme.ACCENT)
        self.t_mem.add_spark(theme.ACCENT, 26)

        self.t_power = widgets.StatTile("GPU 功耗", "W", "gauge", theme.VIOLET)
        self.t_power.add_meter(theme.VIOLET)

        self.t_fan = widgets.StatTile("风扇转速", "%", "fan", theme.ACCENT)
        self.t_fan.add_spark(theme.ACCENT, 26)

        self.t_driver = widgets.StatTile("当前驱动版本", "", "download", theme.OK)
        self.t_driver.set_value(i.driver_nv or "--", sub=f"Windows {i.driver_win or '--'}")

        self.t_state = widgets.StatTile("运行状态", "", "shield", theme.OK)
        self.t_state.set_value("P0", sub="性能状态 / 无节流")

        grid = QGridLayout()
        grid.setSpacing(12)
        for idx, w in enumerate([self.t_util, self.t_vram, self.t_core, self.t_mem]):
            grid.addWidget(w, 0, idx)
            grid.setColumnStretch(idx, 1)
        for idx, w in enumerate([self.t_power, self.t_fan, self.t_driver, self.t_state]):
            grid.addWidget(w, 1, idx)
        for w in (self.t_util, self.t_vram, self.t_core, self.t_mem,
                  self.t_power, self.t_fan, self.t_driver, self.t_state):
            w.setMinimumHeight(112)
        return grid

    # ---------------------------------------------------------------- 底部
    def _bottom(self):
        chart = widgets.Card("实时负载曲线", "最近 5 分钟", "chart")
        self.chart = widgets.LineChart(
            [("temp", "温度 °C"), ("gpu_util", "GPU 使用率 %"), ("vram_pct", "显存占用率 %")],
            y_range=(0, 105))
        self.chart.setMinimumHeight(206)
        chart.add(self.chart, 1)
        chart.body.addLayout(self.chart.legend_layout)

        right = widgets.Card("会话概况", "本次运行累计", "bell")
        self.kv_peak_temp = widgets.KeyValueRow("最高温度")
        self.kv_peak_power = widgets.KeyValueRow("最高功耗")
        self.kv_avg_util = widgets.KeyValueRow("平均使用率")
        self.kv_samples = widgets.KeyValueRow("采样次数")
        self.kv_energy = widgets.KeyValueRow("累计能耗")
        self.kv_throttle = widgets.KeyValueRow("节流状态")
        for kv in (self.kv_peak_temp, self.kv_peak_power, self.kv_avg_util,
                   self.kv_samples, self.kv_energy):
            right.add(kv)
        right.add(widgets.Divider())
        right.add(self.kv_throttle)
        right.body.addStretch(1)

        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(chart, 2)
        row.addWidget(right, 1)
        return row

    # ---------------------------------------------------------------- 刷新
    def on_sample(self, s):
        i = self.identity
        temp = s.get("temp")
        util = s.get("gpu_util")
        mem_used = s.get("mem_used")
        mem_total = s.get("mem_total") or i.vram_mb
        vram_pct = s.get("vram_pct")

        if temp is not None:
            self.g_temp.set_value(temp)
            self.t_util.spark.push(util)
        if util is not None:
            self.t_util.set_value(util, sub=f"SM 占用 · {s.get('clock_sm', '--')} MHz")
            if self.t_util.meter:
                self.t_util.meter.set_value(util)
            self.chart.push("gpu_util", list(range(len(self.monitor.series("gpu_util")))),
                            self.monitor.series("gpu_util"))
        if mem_used is not None:
            used_gb = mem_used / 1024
            self.t_vram.set_value(f"{used_gb:.1f}",
                                  sub=f"共 {mem_total / 1024:.0f} GB · {vram_pct:.0f}%")
            if self.t_vram.meter:
                self.t_vram.meter.set_value(vram_pct or 0)
        if vram_pct is not None:
            self.chart.push("vram_pct", list(range(len(self.monitor.series("vram_pct")))),
                            self.monitor.series("vram_pct"))
        if temp is not None:
            self.chart.push("temp", list(range(len(self.monitor.series("temp")))),
                            self.monitor.series("temp"))

        if s.get("clock_core") is not None:
            self.t_core.set_value(s["clock_core"], sub=f"最高 {s.get('clock_core_max', '--')} MHz")
            self.t_core.spark.push(s["clock_core"])
        if s.get("clock_mem") is not None:
            self.t_mem.set_value(s["clock_mem"], sub=f"最高 {s.get('clock_mem_max', '--')} MHz")
            self.t_mem.spark.push(s["clock_mem"])
        if s.get("power") is not None:
            limit = s.get("power_limit")
            self.g_power.set_value(s["power"])
            self.t_power.set_value(s["power"], sub=f"功耗上限 {limit:g} W" if limit else "--")
            if self.t_power.meter and limit:
                self.t_power.meter.set_value(s["power"] / limit * 100)
        if s.get("fan") is not None:
            self.t_fan.set_value(s["fan"], sub=f"{s.get('fan_count', 1)} 风扇 · 自动曲线")
            self.t_fan.spark.push(s["fan"])

        pst = s.get("pstate")
        reasons = self.monitor.nvml.throttle_reasons(s.get("throttle") or 0)
        reasons = [r for r in reasons if r not in ("GPU 空闲", "显示时钟设置", "显示空闲", "同步增强")]
        if pst is not None:
            self.t_state.set_value(f"P{pst}", sub="无节流" if not reasons else reasons[0])
            if reasons:
                self.t_state.value_label.setStyleSheet(f"color:{theme.WARN};")
            else:
                self.t_state.value_label.setStyleSheet(f"color:{theme.TEXT};")

        sess = self.monitor.session
        self.kv_peak_temp.set_value(f"{sess['temp_max']:.0f} °C" if sess["temp_max"] else "--")
        self.kv_peak_power.set_value(f"{sess['power_max']:.1f} W" if sess["power_max"] else "--")
        if sess["samples"]:
            self.kv_avg_util.set_value(f"{sess['util_sum'] / sess['samples']:.0f} %")
        self.kv_samples.set_value(f"{sess['samples']}")
        if s.get("energy_j") is not None:
            wh = s["energy_j"] / 3600.0
            self.kv_energy.set_value(f"{wh:.1f} Wh（自开机）")
        self.kv_throttle.set_value("、".join(reasons) if reasons else "正常",
                                   theme.WARN if reasons else theme.OK)

    def on_show(self):
        s = self.win.last_sample
        if s:
            self.on_sample(s)
