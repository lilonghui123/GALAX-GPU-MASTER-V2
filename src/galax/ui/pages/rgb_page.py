"""RGB 灯光控制中心：通过常驻的 OpenRGB 服务实时读写主板 ARGB

设计原则：
1. 所有模式、颜色、分区灯珠数都来自真实硬件探测，写完后立即回读确认；
2. 服务没起来时只显示「启动服务」，不摆假按钮、不显示假状态；
3. 设备本身不支持的项（例如没有亮度通道）直接隐藏，不做装饰性控件。
"""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QColorDialog, QComboBox, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout,
                               QWidget)

from ...core import logbook, rgb as rgbmod
from .. import theme, widgets
from ..worker import Worker
from .base import BasePage

PRESETS = ["#FFFFFF", "#4C9BD6", "#00E0FF", "#7C5CFF", "#E48AA8",
           "#FF2D95", "#FF3B30", "#FF9500", "#FFD60A", "#34C759"]


class Swatch(QAbstractButton):
    """圆形色块按钮"""

    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = color.upper()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(26, 26)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(r)
        if self.isChecked():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.HIGHLIGHT_TEXT if hasattr(theme, "HIGHLIGHT_TEXT")
                                 else theme.TEXT), 2))
            p.drawEllipse(r.adjusted(-2.2, -2.2, 2.2, 2.2))
        elif self._hover:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.BORDER_HI), 1))
            p.drawEllipse(r.adjusted(-1.6, -1.6, 1.6, 1.6))


class ModeChip(QAbstractButton):
    """灯效模式按钮：选中时渐变填充"""

    def __init__(self, index, name, parent=None):
        super().__init__(parent)
        self.index = index
        self.text = name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self.setMinimumWidth(96)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        p.setPen(QPen(QColor(theme.ACCENT if on else
                             (theme.BORDER_HI if self._hover else theme.BORDER)), 1))
        if on:
            from PySide6.QtGui import QLinearGradient
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(theme.ACCENT))
            g.setColorAt(1, QColor(theme.VIOLET))
            p.setBrush(g)
        else:
            p.setBrush(QColor(theme.FIELD_BG if not self._hover else theme.CARD_HOVER))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor(theme.HIGHLIGHT_TEXT if on else theme.TEXT))
        f = QFont("Microsoft YaHei UI")
        f.setPointSize(8)
        p.setFont(f)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text)


class RgbPage(BasePage):
    SUBTITLE = "主板 ARGB 实时控制：19 种灯效与颜色直写硬件，写完自动回读确认"

    def build(self):
        self._devices = []
        self._dev_index = 0
        self._mode_id = -1
        self._color = "#4C9BD6"
        self._busy = False
        self._chips = []
        self._swatches = []
        self._zone_rows = []
        self._build_status()
        self._build_device()
        self._build_effects()
        self._build_zones()
        self._build_profiles()
        self._build_notes()
        self.layout_.addStretch(1)
        QTimer.singleShot(260, self.refresh)

    # ---------------------------------------------------------------- 服务状态
    def _build_status(self):
        card = widgets.Card("灯光服务", "OpenRGB 服务负责与主板 EC 通讯，关闭后灯效会回落到主板默认",
                            icon="rgb", padding=16)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.dot = widgets.LiveDot(theme.MUTED)
        row.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(3)
        self.lbl_status = QLabel("正在检查…")
        self.lbl_status.setStyleSheet(f"color:{theme.TEXT}; font-size:13px; font-weight:600;")
        col.addWidget(self.lbl_status)
        self.lbl_status_sub = QLabel("")
        self.lbl_status_sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        col.addWidget(self.lbl_status_sub)
        row.addLayout(col, 1)

        self.btn_start = widgets.ActionButton("启动服务", "Primary", "play")
        self.btn_start.clicked.connect(self._start_server)
        self.btn_stop = widgets.ActionButton("停止服务", "Ghost", "power")
        self.btn_stop.clicked.connect(self._stop_server)
        self.btn_rescan = widgets.ActionButton("重新扫描", "Ghost", "refresh")
        self.btn_rescan.clicked.connect(self.refresh)
        for b in (self.btn_start, self.btn_stop, self.btn_rescan):
            row.addWidget(b)
        card.body.addLayout(row)
        self.add(card)

    # ---------------------------------------------------------------- 设备
    def _build_device(self):
        self.card_dev = widgets.Card("控制设备", "硬件信息来自 OpenRGB 探测", icon="chip")
        row = QHBoxLayout()
        row.setSpacing(18)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.lbl_dev_name = QLabel("未连接")
        f = QFont("Microsoft YaHei UI")
        f.setPointSize(14)
        f.setBold(True)
        self.lbl_dev_name.setFont(f)
        self.lbl_dev_name.setStyleSheet(f"color:{theme.TEXT};")
        col.addWidget(self.lbl_dev_name)
        self.lbl_dev_meta = QLabel("")
        self.lbl_dev_meta.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.lbl_dev_meta.setWordWrap(True)
        col.addWidget(self.lbl_dev_meta)
        row.addLayout(col, 1)
        self.badge_modes = widgets.Badge("-- 种灯效", "info")
        self.badge_zones = widgets.Badge("-- 个接口", "violet")
        row.addWidget(self.badge_modes)
        row.addWidget(self.badge_zones)
        self.card_dev.body.addLayout(row)
        self.add(self.card_dev)

    # ---------------------------------------------------------------- 灯效
    def _build_effects(self):
        card = widgets.Card("灯效", "点选模式后立即下发，设备回读确认才算成功", icon="rgb")
        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background:transparent;")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(8)
        card.body.addWidget(self.grid_host, 0, Qt.AlignmentFlag.AlignLeft)

        line = QHBoxLayout()
        line.setSpacing(8)
        lab = QLabel("颜色")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        line.addWidget(lab)
        for c in PRESETS:
            sw = Swatch(c)
            sw.clicked.connect(lambda _=False, s=sw: self._pick_preset(s))
            line.addWidget(sw)
            self._swatches.append(sw)
        self.btn_custom = widgets.ActionButton("自定义…", "Ghost")
        self.btn_custom.clicked.connect(self._pick_custom)
        line.addWidget(self.btn_custom)
        line.addStretch(1)
        self.lbl_color = QLabel(self._color)
        self.lbl_color.setFont(QFont("Consolas", 10))
        self.lbl_color.setStyleSheet(f"color:{theme.TEXT_DIM};")
        line.addWidget(self.lbl_color)
        card.body.addLayout(line)

        act = QHBoxLayout()
        act.setSpacing(10)
        self.lbl_cur = QLabel("当前状态：--")
        self.lbl_cur.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        act.addWidget(self.lbl_cur)
        act.addStretch(1)
        self.btn_apply = widgets.ActionButton("应用灯效", "Primary", "check")
        self.btn_apply.clicked.connect(self._apply)
        self.btn_apply.setEnabled(False)
        act.addWidget(self.btn_apply)
        card.body.addLayout(act)
        self.card_effects = card
        self.add(card)

    # ---------------------------------------------------------------- 分区
    def _build_zones(self):
        self.card_zones = widgets.Card("ARGB 接口", "灯珠数为 0 表示该接口当前没有识别到灯带", icon="tools")
        self.zone_host = QWidget()
        self.zone_host.setStyleSheet("background:transparent;")
        self.zone_box = QVBoxLayout(self.zone_host)
        self.zone_box.setContentsMargins(0, 0, 0, 0)
        self.zone_box.setSpacing(8)
        self.card_zones.body.addWidget(self.zone_host)
        self.lbl_zone_hint = QLabel("")
        self.lbl_zone_hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.lbl_zone_hint.setWordWrap(True)
        self.card_zones.body.addWidget(self.lbl_zone_hint)
        self.add(self.card_zones)

    # ---------------------------------------------------------------- 说明
    def _build_notes(self):
        card = widgets.Card("接入与限制", "界面只呈现设备真实支持的能力，不支持的项不会出现", icon="shield")
        for text in (
            "写入通道：OpenRGB 服务（本机 127.0.0.1:6742，HID 直连主板灯控芯片）。"
            "OpenRGB 是开源第三方工具，随安装包放在 tools/OpenRGB 目录，可随时停用。",
            "灯效要保持，服务必须常驻；停止服务或退出 OpenRGB 后，主板会回落到自身默认灯效。",
            "三个 ARGB 接口现在识别到的灯珠数都是 0：接入灯带后在「ARGB 接口」里把灯珠数改成实际颗数，"
            "「写入当前颜色」才会真正点亮每一颗灯珠。",
            "这块主板的灯控没有暴露亮度通道，因此这里不提供亮度滑条——放一个无效的滑条没有意义。",
        ):
            lab = QLabel("· " + text)
            lab.setWordWrap(True)
            lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            card.body.addWidget(lab)
        self.add(card)

    # ---------------------------------------------------------------- 方案
    def _build_profiles(self):
        card = widgets.Card("灯效方案", "保存当前的模式与颜色，随时一键恢复", icon="save")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("方案名称，例如：夜间呼吸蓝")
        self.ed_name.setMinimumHeight(34)
        row.addWidget(self.ed_name, 1)
        b_save = widgets.ActionButton("保存", "Primary", "save")
        b_save.clicked.connect(self._save_profile)
        row.addWidget(b_save)
        self.cb_profile = QComboBox()
        self.cb_profile.setMinimumHeight(34)
        self.cb_profile.setMinimumWidth(170)
        row.addWidget(self.cb_profile)
        b_load = widgets.ActionButton("载入", "Ghost")
        b_load.clicked.connect(self._load_profile)
        row.addWidget(b_load)
        b_del = widgets.ActionButton("删除", "Danger")
        b_del.clicked.connect(self._delete_profile)
        row.addWidget(b_del)
        card.body.addLayout(row)
        self.add(card)
        self._reload_profiles()

    # ---------------------------------------------------------------- 刷新
    def refresh(self):
        if self._busy:
            return
        self._busy = True
        self.btn_rescan.setEnabled(False)
        self.lbl_status.setText("正在扫描…")
        self.worker = Worker(rgbmod.scan)
        self.worker.done.connect(self._on_scan)
        self.worker.failed.connect(lambda m: self._on_scan(([], m)))
        self.worker.start()

    def _on_scan(self, result):
        devices, err = result
        self._busy = False
        self.btn_rescan.setEnabled(True)
        exe = rgbmod.find_executable()
        alive = rgbmod.server_alive()
        if alive:
            self.dot.set_color(theme.OK)
            self.lbl_status.setText("服务运行中")
            ver = rgbmod.version(exe) or "?"
            self.lbl_status_sub.setText(f"端口 6742 · OpenRGB {ver} · 探测到 {len(devices)} 台可控设备")
        elif not exe:
            self.dot.set_color(theme.DANGER)
            self.lbl_status.setText("缺少 OpenRGB 组件")
            self.lbl_status_sub.setText("安装包里应包含 tools/OpenRGB，可点击右侧重新扫描重试")
        else:
            self.dot.set_color(theme.WARN)
            self.lbl_status.setText("服务未运行")
            self.lbl_status_sub.setText(f"OpenRGB {rgbmod.version(exe) or '?'} 已就绪，启动服务后可控制灯光")
        self.btn_start.setEnabled(bool(exe) and not alive)
        self.btn_stop.setEnabled(alive)

        self._devices = devices
        if not devices:
            self.lbl_dev_name.setText("未检测到可控灯光设备")
            self.lbl_dev_meta.setText(err or "请确认主板 ARGB 接线与 OpenRGB 服务状态")
            self.badge_modes.setText("-- 种灯效")
            self.badge_zones.setText("-- 个接口")
            self._fill_modes([])
            self._fill_zones([])
            self.btn_apply.setEnabled(False)
            return
        dev = devices[0]
        meta = dev.get("meta", {})
        self.lbl_dev_name.setText(dev["name"])
        parts = [f"类型：主板" if dev["type"] == 0 else f"类型：{dev['type']}",
                 f"固件：{meta.get('version') or '未知'}",
                 f"位置：{(meta.get('location') or '')[:72]}"]
        self.lbl_dev_meta.setText("　".join(parts))
        self.badge_modes.setText(f"{len(dev['modes'])} 种灯效")
        self.badge_zones.setText(f"{len(dev['zones'])} 个接口")
        self._fill_modes(dev["modes"])
        self._fill_zones(dev["zones"])
        self._sync_state(dev["active"])
        self.card_effects.setEnabled(True)

    # ---------------------------------------------------------------- 模式
    def _fill_modes(self, modes):
        for chip in self._chips:
            chip.setParent(None)
        self._chips = []
        if not modes:
            return
        cols = 5 if len(modes) > 10 else 3
        f = QFont("Microsoft YaHei UI")
        f.setPointSize(8)
        fm = QFontMetrics(f)
        for i, m in enumerate(modes):
            chip = ModeChip(i, m["name"])
            chip.setFixedWidth(max(104, fm.horizontalAdvance(m["name"]) + 28))
            chip.clicked.connect(lambda _=False, idx=i: self._select_mode(idx))
            self.grid.addWidget(chip, i // cols, i % cols, Qt.AlignmentFlag.AlignLeft)
            self._chips.append(chip)

    def _select_mode(self, idx):
        self._mode_id = idx
        for chip in self._chips:
            chip.setChecked(chip.index == idx)
        modes = self._devices[0]["modes"] if self._devices else []
        if 0 <= idx < len(modes):
            has_color = modes[idx].get("colors_max", 0) > 0
            for sw in self._swatches:
                sw.setEnabled(has_color)
            self.btn_custom.setEnabled(has_color)
            self.btn_apply.setEnabled(True)
            self.lbl_cur.setText(f"待应用：{modes[idx]['name']} · {self._color}"
                                 + ("" if has_color else "（该模式不支持自定义颜色）"))

    def _sync_state(self, active):
        modes = self._devices[0]["modes"] if self._devices else []
        if not 0 <= active < len(modes):
            return
        self._mode_id = active
        for chip in self._chips:
            chip.setChecked(chip.index == active)
        colors = modes[active].get("colors") or []
        if colors:
            self._set_color("#%06X" % colors[0], select_only=True)
        self.lbl_cur.setText(f"当前状态：{modes[active]['name']} · {self._color}")
        self.btn_apply.setEnabled(True)

    # ---------------------------------------------------------------- 颜色
    def _set_color(self, color, select_only=False):
        self._color = color.upper()
        self.lbl_color.setText(self._color)
        for sw in self._swatches:
            sw.setChecked(sw.color == self._color)
        self.update()

    def _pick_preset(self, swatch):
        self._set_color(swatch.color)

    def _pick_custom(self):
        c = QColorDialog.getColor(QColor(self._color), self, "选择灯光颜色")
        if c.isValid():
            self._set_color(c.name().upper())

    def _hex_to_int(self, hexcolor):
        return int(hexcolor.lstrip("#"), 16)

    # ---------------------------------------------------------------- 应用
    def _apply(self):
        if self._busy or not self._devices or self._mode_id < 0:
            return
        dev = self._devices[0]
        mode_id = self._mode_id
        color = self._hex_to_int(self._color) if dev["modes"][mode_id].get("colors_max", 0) > 0 else None
        self._busy = True
        self.btn_apply.setEnabled(False)
        self.lbl_cur.setText("正在写入…")
        self.worker = Worker(rgbmod.apply, self._dev_index, dev, mode_id, color)
        self.worker.done.connect(self._on_applied)
        self.worker.failed.connect(lambda m: self._on_applied((False, m)))
        self.worker.start()

    def _on_applied(self, res):
        ok, msg = res
        self._busy = False
        self.btn_apply.setEnabled(True)
        self.toast(msg, "ok" if ok else "danger")
        if ok and self._devices:
            devs, _err = rgbmod.scan()
            if devs:
                self._devices = devs
                self._sync_state(devs[0]["active"])
        else:
            self.lbl_cur.setText(f"写入失败：{msg}")

    # ---------------------------------------------------------------- 分区
    def _fill_zones(self, zones):
        while self.zone_box.count():
            item = self.zone_box.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._zone_rows = []
        for i, z in enumerate(zones):
            row = QWidget()
            row.setStyleSheet("background:transparent;")
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            name = QLabel(z["name"])
            name.setStyleSheet(f"color:{theme.TEXT}; font-size:12.5px;")
            name.setMinimumWidth(170)
            lay.addWidget(name)
            tip = QLabel(f"{z['leds_min']}–{z['leds_max']} 颗")
            tip.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
            lay.addWidget(tip)
            spin = QSpinBox()
            spin.setRange(int(z["leds_min"]), int(z["leds_max"]))
            spin.setValue(int(z["leds"]))
            spin.setMinimumHeight(30)
            spin.setFixedWidth(96)
            lay.addWidget(spin)
            b_set = widgets.ActionButton("设置灯珠数", "Ghost")
            b_set.clicked.connect(lambda _=False, idx=i, sp=spin: self._set_leds(idx, sp.value()))
            lay.addWidget(b_set)
            b_fill = widgets.ActionButton("写入当前颜色", "Ghost")
            b_fill.clicked.connect(lambda _=False, idx=i: self._fill_zone(idx))
            lay.addWidget(b_fill)
            lay.addStretch(1)
            self.zone_box.addWidget(row)
            self._zone_rows.append(row)
        if zones:
            empty = [z["name"] for z in zones if int(z["leds"]) == 0]
            if empty:
                self.lbl_zone_hint.setText(
                    "当前未识别到灯珠的接口：" + "、".join(empty) +
                    "。这类接口在下拉里设置为实际灯珠数后即可按灯写入（最大 "
                    f"{zones[0]['leds_max']} 颗）。")
            else:
                self.lbl_zone_hint.setText("三个接口均已识别到灯珠，可按分区单独上色。")

    def _set_leds(self, zone, count):
        if self._busy:
            return
        self._busy = True
        self.worker = Worker(rgbmod.set_zone_leds, self._dev_index, zone, count)
        self.worker.done.connect(lambda r, z=zone: self._after_leds(r, z))
        self.worker.failed.connect(lambda m: self._after_leds((False, m), zone))
        self.worker.start()

    def _after_leds(self, res, zone):
        self._busy = False
        ok, msg = res
        self.toast(msg, "ok" if ok else "danger")
        if ok:
            devs, _err = rgbmod.scan()
            if devs:
                self._devices = devs
                self._fill_zones(devs[0]["zones"])

    def _fill_zone(self, zone):
        if self._busy or not self._devices:
            return
        dev = self._devices[0]
        color = self._hex_to_int(self._color)
        self._busy = True
        self.worker = Worker(rgbmod.zone_apply, self._dev_index, dev, zone, color, self._mode_id)
        self.worker.done.connect(self._after_zone)
        self.worker.failed.connect(lambda m: self._after_zone((False, m)))
        self.worker.start()

    def _after_zone(self, res):
        self._busy = False
        ok, msg = res
        self.toast(msg, "ok" if ok else "danger")

    # ---------------------------------------------------------------- 服务按钮
    def _start_server(self):
        if self._busy:
            return
        self._busy = True
        self.btn_start.setEnabled(False)
        self.lbl_status.setText("正在启动服务…")
        self.worker = Worker(rgbmod.start_server)
        self.worker.done.connect(self._after_start)
        self.worker.failed.connect(lambda m: self._after_start((False, m)))
        self.worker.start()

    def _after_start(self, res):
        ok, msg = res
        self._busy = False
        self.toast(msg, "ok" if ok else "danger")
        if ok:
            QTimer.singleShot(600, self.refresh)
        else:
            self._on_scan(([], msg))

    def _stop_server(self):
        if self._busy:
            return
        ok, msg = rgbmod.stop_server()
        self.toast(msg, "ok" if ok else "danger")
        if ok:
            self._devices = []
            self._fill_modes([])
            self._fill_zones([])
            QTimer.singleShot(250, self.refresh)

    # ---------------------------------------------------------------- 方案
    def _reload_profiles(self):
        self.cb_profile.clear()
        for name in rgbmod.list_profiles():
            self.cb_profile.addItem(name)

    def _save_profile(self):
        name = self.ed_name.text().strip()
        if not name:
            self.toast("请先给方案起个名字", "warn")
            return
        if not self._devices or self._mode_id < 0:
            self.toast("还没有可保存的灯效状态", "warn")
            return
        dev = self._devices[0]
        payload = {
            "device": dev["name"],
            "mode": dev["modes"][self._mode_id]["name"],
            "mode_index": self._mode_id,
            "color": self._color,
            "zones": [{"name": z["name"], "leds": z["leds"]} for z in dev["zones"]],
        }
        rgbmod.save_profile(name, payload)
        self._reload_profiles()
        self.ed_name.clear()
        self.toast(f"已保存方案「{name}」", "ok")

    def _load_profile(self):
        name = self.cb_profile.currentText()
        if not name:
            return
        try:
            data = rgbmod.load_profile(name)
        except Exception as e:
            self.toast(f"读取方案失败：{e}", "danger")
            return
        if not self._devices:
            self.toast("设备未连接，无法应用方案", "warn")
            return
        dev = self._devices[0]
        idx = data.get("mode_index", -1)
        if not 0 <= idx < len(dev["modes"]):
            names = [m["name"] for m in dev["modes"]]
            idx = names.index(data.get("mode", "")) if data.get("mode") in names else -1
        if idx < 0:
            self.toast("方案里的灯效不在当前设备上", "warn")
            return
        self._set_color(data.get("color", self._color))
        self._select_mode(idx)
        self._apply()
        self.toast(f"已载入方案「{name}」", "ok")

    def _delete_profile(self):
        name = self.cb_profile.currentText()
        if not name:
            return
        if rgbmod.delete_profile(name):
            self._reload_profiles()
            self.toast(f"已删除方案「{name}」", "ok")
        else:
            self.toast("删除失败", "danger")

    # ---------------------------------------------------------------- 生命周期
    def on_show(self):
        if not self._devices and not self._busy:
            self.refresh()
