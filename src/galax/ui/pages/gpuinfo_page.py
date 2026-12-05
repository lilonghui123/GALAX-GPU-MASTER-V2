"""显卡信息页：型号 / 规格 / 驱动 / 接口 / 能力"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import theme, widgets
from .base import BasePage


class InfoPage(BasePage):
    SUBTITLE = "硬件识别、规格与驱动能力检测（数据来自 NVML / NVAPI / Windows PnP）"

    def build(self):
        self.add(self._identity_card())
        self.add(self._specs())

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._driver_card(), 0, 0)
        grid.addWidget(self._pcie_card(), 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.add(grid)

        self.add(self._cap_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 身份
    def _identity_card(self):
        i = self.identity
        card = widgets.Card(padding=18)
        lay = QHBoxLayout()
        lay.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(7)
        row = QHBoxLayout()
        row.setSpacing(7)
        row.addWidget(widgets.Badge("影驰 GALAX" if i.is_galax else "非影驰显卡",
                                    "violet" if i.is_galax else "idle"))
        if i.vram_type:
            row.addWidget(widgets.Badge(
                f"{i.vram_type} · {i.vram_mb // 1024 if i.vram_mb else '--'} GB", "info"))
        if i.pcie_gen:
            row.addWidget(widgets.Badge(f"PCIe {i.pcie_gen}.0 ×{i.pcie_width}", "ok"))
        row.addStretch(1)
        left.addLayout(row)

        title = QLabel(i.gpu_name)
        title.setStyleSheet(f"color:{theme.TEXT}; font-size:20px; font-weight:700;")
        left.addWidget(title)
        sub = QLabel(f"设备 ID 10DE:{i.device_id or '----'}   ·   子系统 {i.subsys or '----'}"
                     f"   ·   {i.pnp.split(chr(92))[0] if i.pnp else 'PCI'}")
        sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11px; font-family:Consolas;")
        sub.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        left.addWidget(sub)
        left.addStretch(1)
        lay.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(0)
        self.kv_vendor = widgets.KeyValueRow("厂商识别")
        self.kv_vendor.set_value("影驰 GALAX（SUBSYS 1B4C）" if i.is_galax else "未匹配影驰厂商 ID")
        self.kv_bus = widgets.KeyValueRow("PCI 总线位置")
        self.kv_bus.set_value((i.sample0 or {}).get("pci_bus") or "--")
        self.kv_state = widgets.KeyValueRow("当前性能状态")
        self.kv_state.set_value("P--")
        self.kv_pnp = widgets.KeyValueRow("PnP 路径")
        self.kv_pnp.set_value((i.pnp or "--")[-24:])
        for w in (self.kv_vendor, self.kv_bus, self.kv_state, self.kv_pnp):
            right.addWidget(w)
        lay.addLayout(right, 0)

        card.body.addLayout(lay)
        card.setMinimumHeight(140)
        return card

    # ---------------------------------------------------------------- 规格
    def _specs(self):
        i = self.identity
        grid = QGridLayout()
        grid.setSpacing(12)

        c1 = widgets.Card("显存规格", "NVML", "chip")
        self.kv_mem_size = widgets.KeyValueRow("显存容量", f"{i.vram_mb} MB" if i.vram_mb else "--", mono=True)
        self.kv_mem_type = widgets.KeyValueRow("显存类型", i.vram_type or "未匹配", mono=True)
        self.kv_mem_bus = widgets.KeyValueRow("显存位宽", f"{i.bus_width} bit" if i.bus_width else "--", mono=True)
        self.kv_mem_bw = widgets.KeyValueRow("理论带宽", f"{i.bandwidth:g} GB/s" if i.bandwidth else "--", mono=True)
        self.kv_mem_used = widgets.KeyValueRow("当前占用", "--", mono=True)
        for w in (self.kv_mem_size, self.kv_mem_type, self.kv_mem_bus, self.kv_mem_bw, self.kv_mem_used):
            c1.add(w)

        c2 = widgets.Card("频率", "当前值 / 硬件上限", "gauge")
        self.kv_core = widgets.KeyValueRow("核心频率", "--", mono=True)
        self.kv_core_max = widgets.KeyValueRow("核心上限", f"{i.cap.clock_max} MHz" if i.cap.clock_max else "--", mono=True)
        self.kv_mem = widgets.KeyValueRow("显存频率", "--", mono=True)
        self.kv_mem_max = widgets.KeyValueRow("显存上限", f"{i.cap.mem_clock_max} MHz" if i.cap.mem_clock_max else "--", mono=True)
        self.kv_volt = widgets.KeyValueRow("GPU 电压", f"{i.cap.voltage:.3f} V" if i.cap.voltage else "不可用", mono=True)
        for w in (self.kv_core, self.kv_core_max, self.kv_mem, self.kv_mem_max, self.kv_volt):
            c2.add(w)

        c3 = widgets.Card("功耗与温度", "NVML 传感器", "bell")
        self.kv_power = widgets.KeyValueRow("当前功耗", "--", mono=True)
        self.kv_plimit = widgets.KeyValueRow("功耗上限", "--", mono=True)
        self.kv_prange = widgets.KeyValueRow(
            "可调范围", f"{i.cap.power_min:g} – {i.cap.power_max:g} W" if i.cap.power_min else "--", mono=True)
        self.kv_temp = widgets.KeyValueRow("当前温度", "--", mono=True)
        self.kv_tmax = widgets.KeyValueRow(
            "降频阈值", f"{i.cap.temp_slowdown} °C" if i.cap.temp_slowdown else "--", mono=True)
        for w in (self.kv_power, self.kv_plimit, self.kv_prange, self.kv_temp, self.kv_tmax):
            c3.add(w)

        for idx, c in enumerate((c1, c2, c3)):
            grid.addWidget(c, 0, idx)
            grid.setColumnStretch(idx, 1)
        return grid

    # ---------------------------------------------------------------- 驱动
    def _driver_card(self):
        i = self.identity
        card = widgets.Card("驱动版本", "注册表 + NVML", "download")
        for k, v in (("NVIDIA 驱动版本", i.driver_nv or "--"),
                     ("Windows 驱动版本", i.driver_win or "--"),
                     ("发布日期", i.driver_date or "--"),
                     ("驱动 INF", i.driver_inf or "--"),
                     ("提供商", i.driver_provider or "--")):
            card.add(widgets.KeyValueRow(k, v, mono=True))
        btn = widgets.ActionButton("前往驱动管理", "Ghost", "download")
        btn.clicked.connect(lambda: self.win.goto("driver"))
        row = QHBoxLayout()
        row.addWidget(btn)
        row.addStretch(1)
        card.body.addLayout(row)
        card.body.addStretch(1)
        return card

    def _pcie_card(self):
        i = self.identity
        card = widgets.Card("接口与 BIOS", "链路状态实时读取", "shield")
        self.kv_pcie = widgets.KeyValueRow("PCIe 链路", "--", mono=True)
        self.kv_pcie_max = widgets.KeyValueRow(
            "最大支持", f"Gen {i.pcie_gen} ×{i.pcie_width}" if i.pcie_gen else "--", mono=True)
        self.kv_vbios = widgets.KeyValueRow("显卡 BIOS", i.vbios or "--", mono=True)
        self.kv_bios_note = widgets.KeyValueRow("BIOS 写入", "已禁用 · 不改写显卡 BIOS", mono=True)
        self.kv_energy = widgets.KeyValueRow("累计能耗", "--", mono=True)
        for w in (self.kv_pcie, self.kv_pcie_max, self.kv_vbios, self.kv_bios_note, self.kv_energy):
            card.add(w)
        card.body.addStretch(1)
        return card

    # ---------------------------------------------------------------- 能力
    def _cap_card(self):
        card = widgets.Card("硬件能力检测", "不支持的项明确标注，不提供虚假读数", "shield")
        rows = self.identity.cap.report()
        names = {
            "power_limit": "功耗上限调节",
            "core_clock": "核心频率调节",
            "mem_clock": "显存频率调节",
            "fan_write": "风扇转速写入",
            "voltage": "GPU 电压读数",
            "oc_offset": "频率偏移超频",
        }
        grid = QGridLayout()
        grid.setSpacing(6)
        for idx, (key, (ok, detail)) in enumerate(rows.items()):
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 4, 0, 4)
            lay.setSpacing(10)
            lay.addWidget(widgets.Icon("check" if ok else "warn", 14,
                                       theme.OK if ok else theme.WARN))
            name = QLabel(names.get(key, key))
            name.setStyleSheet(f"color:{theme.TEXT}; font-size:12px;")
            name.setFixedWidth(110)
            lay.addWidget(name)
            badge = widgets.Badge("可用" if ok else "不可用", "ok" if ok else "warn")
            lay.addWidget(badge)
            lab = QLabel(detail)
            lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            lab.setWordWrap(True)
            lay.addWidget(lab, 1)
            grid.addWidget(row, idx // 2, idx % 2)
        card.body.addLayout(grid)

        btn = widgets.ActionButton("复制完整信息", "Ghost", "save")
        btn.clicked.connect(self._copy_all)
        row = QHBoxLayout()
        row.addWidget(btn)
        row.addStretch(1)
        card.body.addLayout(row)
        return card

    def _copy_all(self):
        i = self.identity
        s = self.win.last_sample or {}
        lines = [
            "GALAX GPU MASTER 硬件信息",
            f"显卡：{i.gpu_name}",
            f"厂商：{'影驰 GALAX' if i.is_galax else '未知'}  子系统：{i.subsys}",
            f"显存：{i.vram_mb} MB {i.vram_type or ''} {i.bus_width} bit · {i.bandwidth} GB/s",
            f"核心频率：{s.get('clock_core')} MHz（上限 {i.cap.clock_max}）",
            f"显存频率：{s.get('clock_mem')} MHz（上限 {i.cap.mem_clock_max}）",
            f"驱动：NVIDIA {i.driver_nv} / Windows {i.driver_win}（{i.driver_date}）",
            f"INF：{i.driver_inf}",
            f"VBIOS：{i.vbios}",
            f"PCIe：Gen{s.get('pcie_gen')} ×{s.get('pcie_width')}",
        ]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.toast("显卡信息已复制到剪贴板", "ok")

    # ---------------------------------------------------------------- 刷新
    def on_sample(self, s):
        if s.get("mem_used") is not None and s.get("mem_total"):
            self.kv_mem_used.set_value(
                f"{s['mem_used']} / {s['mem_total']} MB（{s.get('vram_pct', 0):.0f}%）")
        if s.get("clock_core") is not None:
            self.kv_core.set_value(f"{s['clock_core']} MHz")
        if s.get("clock_mem") is not None:
            self.kv_mem.set_value(f"{s['clock_mem']} MHz")
        if s.get("power") is not None:
            self.kv_power.set_value(f"{s['power']} W")
        if s.get("power_limit") is not None:
            self.kv_plimit.set_value(f"{s['power_limit']:g} W")
        if s.get("temp") is not None:
            self.kv_temp.set_value(f"{s['temp']} °C")
        if s.get("pstate") is not None:
            self.kv_state.set_value(f"P{s['pstate']}")
        if s.get("pcie_gen") is not None:
            self.kv_pcie.set_value(f"Gen {s['pcie_gen']} ×{s.get('pcie_width')}")
        if s.get("voltage") is not None:
            self.kv_volt.set_value(f"{s['voltage']:.3f} V")
        if s.get("energy_j") is not None:
            self.kv_energy.set_value(f"{s['energy_j'] / 3600:.1f} Wh（自开机累计）")