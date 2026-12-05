"""超频调节页：功耗上限、频率锁定、性能预设、自定义配置（全部走 nvidia-smi 官方接口）"""
import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)

from ...core import logbook, privilege, tuning
from .. import theme, widgets
from ..dialogs import TextViewerDialog
from .base import BasePage


class TuningPage(BasePage):
    SUBTITLE = "通过 NVIDIA 官方 nvidia-smi 执行功耗与频率设置；未公开的驱动结构体一律不写入"

    def build(self):
        self._cur = tuning.query() if tuning.smi_available() else None
        self.add(self._admin_bar())
        self.add(self._state_card())
        self.add(self._preset_card())

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._power_card(), 0, 0)
        grid.addWidget(self._clock_card(), 0, 1)
        grid.addWidget(self._mem_card(), 1, 0)
        grid.addWidget(self._unavailable_card(), 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.add(grid)

        self.add(self._profile_card())
        self.add(self._danger_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 权限
    def _admin_bar(self):
        card = widgets.Card(padding=14)
        lay = QHBoxLayout()
        lay.setSpacing(10)
        if privilege.is_admin():
            lay.addWidget(widgets.Icon("shield", 16, theme.OK))
            lab = QLabel("当前以管理员权限运行，显卡调节功能可正常写入。")
            lab.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
            lay.addWidget(lab)
            lay.addStretch(1)
        else:
            lay.addWidget(widgets.Icon("warn", 16, theme.WARN))
            lab = QLabel("当前为标准权限：监控读取正常，但写入功耗/频率会被驱动拒绝"
                         "（nvidia-smi 返回 Insufficient Permissions）。")
            lab.setStyleSheet(f"color:{theme.WARN}; font-size:12px;")
            lab.setWordWrap(True)
            lay.addWidget(lab, 1)
            btn = widgets.ActionButton("以管理员权限重启", "Primary", "shield")
            btn.clicked.connect(self._elevate)
            lay.addWidget(btn)
        card.body.addLayout(lay)
        return card

    def _elevate(self):
        if privilege.relaunch_as_admin():
            self.toast("已在管理员进程中启动新实例，请关闭当前窗口", "ok", 4000)
        else:
            self.toast("提权被取消或失败", "warn")

    # ---------------------------------------------------------------- 状态
    def _state_card(self):
        card = widgets.Card("当前设置", "读取自 nvidia-smi（真实生效值）", "gauge")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.badges = {}
        for key, label in (("power", "功耗上限"), ("core", "核心频率"),
                           ("mem", "显存频率"), ("temp", "当前温度")):
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(3)
            t = QLabel(label)
            t.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
            val = QLabel("--")
            f = val.font()
            f.setFamily("Consolas")
            f.setPointSize(15)
            f.setBold(True)
            val.setFont(f)
            val.setStyleSheet(f"color:{theme.TEXT};")
            v.addWidget(t)
            v.addWidget(val)
            row.addWidget(box, 1)
            self.badges[key] = val
        card.body.addLayout(row)

        self.perm_note = QLabel("")
        self.perm_note.setWordWrap(True)
        self.perm_note.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(self.perm_note)

        row2 = QHBoxLayout()
        btn = widgets.ActionButton("刷新当前值", "Ghost", "refresh")
        btn.clicked.connect(self.refresh_state)
        row2.addWidget(btn)
        row2.addStretch(1)
        card.body.addLayout(row2)
        self.refresh_state()
        return card

    def refresh_state(self):
        d = tuning.query()
        self._cur = d
        if not d:
            for v in self.badges.values():
                v.setText("--")
            self.perm_note.setText("nvidia-smi 不可用，无法读取当前设置。")
            return
        self.badges["power"].setText(f"{d.get('power_limit') or '--'} W")
        self.badges["core"].setText(f"{d.get('clock_core') or '--'} MHz")
        self.badges["mem"].setText(f"{d.get('clock_mem') or '--'} MHz")
        self.badges["temp"].setText(f"{d.get('temp') or '--'} °C")
        self.perm_note.setText(
            f"出厂功耗 {d.get('power_default')} W · 可调范围 {d.get('power_min')}–{d.get('power_max')} W"
            f" · 核心上限 {d.get('clock_max')} MHz · 持久模式 {d.get('persistence')}")

    # ---------------------------------------------------------------- 预设
    def _preset_card(self):
        card = widgets.Card("性能模式", "一键组合功耗与频率策略，全部为真实写入", "power")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.seg = widgets.SegmentedControl(["性能模式", "均衡模式", "静音模式"],
                                            self.cfg.get("active_profile") or "均衡模式")
        self.seg.setMinimumWidth(300)
        row.addWidget(self.seg)
        btn = widgets.ActionButton("应用模式", "Primary", "check")
        btn.clicked.connect(self._apply_preset)
        row.addWidget(btn)
        row.addStretch(1)
        card.body.addLayout(row)
        hint = QLabel("性能模式：功耗上限拉到硬件最大值并锁定高频；均衡模式：恢复出厂功耗与自动频率；"
                      "静音模式：功耗降到出厂约 85% 并压低核心频率上限，以降低风扇噪音。")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(hint)
        return card

    def _apply_preset(self):
        name = self.seg.current()
        ok, msg, _ = tuning.apply_preset(name, self.identity.cap, self._cur)
        self.cfg.set("active_profile", name)
        self._after(ok, f"{name}：" + msg)
        self.refresh_state()

    # ---------------------------------------------------------------- 功耗
    def _power_card(self):
        cap = self.identity.cap
        card = widgets.Card("功耗上限（Power Limit）", "nvidia-smi -pl", "power")
        if not cap.power_limit:
            return card.add(self._unavailable_label("当前显卡未通过 NVML 报告功耗范围，无法调节"))
        lo, hi = int(cap.power_min), int(cap.power_max)
        cur = int((self._cur or {}).get("power_limit") or cap.power_default or hi)
        self.slider_power = widgets.ValueSlider(lo, hi, max(lo, min(hi, cur)), " W", step=1)
        card.add(self.slider_power)
        row = QHBoxLayout()
        row.setSpacing(8)
        info = QLabel(f"可调范围 {lo}–{hi} W · 出厂默认 {cap.power_default} W")
        info.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        row.addWidget(info)
        row.addStretch(1)
        b1 = widgets.ActionButton("应用", "Primary", "check")
        b1.clicked.connect(self._apply_power)
        row.addWidget(b1)
        b2 = widgets.ActionButton("恢复出厂", "Ghost", "refresh")
        b2.clicked.connect(self._reset_power)
        row.addWidget(b2)
        card.body.addLayout(row)
        return card

    def _apply_power(self):
        ok, msg = tuning.set_power_limit(self.slider_power.value())
        self._after(ok, msg)
        self.refresh_state()

    def _reset_power(self):
        target = (self._cur or {}).get("power_default")
        if target is None:
            self.toast("读取出厂功耗失败，请先刷新", "warn")
            return
        ok, msg = tuning.set_power_limit(target)
        if ok:
            self.slider_power.set_value(int(target))
        self._after(ok, msg)
        self.refresh_state()

    # ---------------------------------------------------------------- 频率
    def _clock_card(self):
        cap = self.identity.cap
        card = widgets.Card("核心频率锁定", "nvidia-smi -lgc 最低,最高", "gauge")
        top = int(cap.clock_max or 3000)
        cur_hi = int((self._cur or {}).get("clock_max") or top)
        self.slider_core_min = widgets.ValueSlider(300, top, max(300, int(top * 0.7)), " MHz", step=15)
        self.slider_core_max = widgets.ValueSlider(300, top, max(300, min(top, cur_hi)), " MHz", step=15)
        for text, w in (("最低频率", self.slider_core_min), ("最高频率", self.slider_core_max)):
            lab = QLabel(text)
            lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            card.add(lab)
            card.add(w)

        row = QHBoxLayout()
        row.setSpacing(8)
        note = QLabel(f"硬件最高 {top} MHz · 数值由驱动按显示控制器允许范围校验")
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        row.addWidget(note)
        row.addStretch(1)
        b1 = widgets.ActionButton("锁定频率", "Primary", "check")
        b1.clicked.connect(self._lock_core)
        row.addWidget(b1)
        b2 = widgets.ActionButton("解除锁定", "Ghost", "refresh")
        b2.clicked.connect(self._unlock_core)
        row.addWidget(b2)
        card.body.addLayout(row)
        return card

    def _lock_core(self):
        lo, hi = self.slider_core_min.value(), self.slider_core_max.value()
        if lo >= hi:
            self.toast("最低频率必须小于最高频率", "warn")
            return
        ok, msg = tuning.lock_core_clock(lo, hi)
        self._after(ok, msg)
        self.refresh_state()

    def _unlock_core(self):
        ok, msg = tuning.reset_core_clock()
        self._after(ok, msg)
        self.refresh_state()

    def _mem_card(self):
        cap = self.identity.cap
        card = widgets.Card("显存频率锁定", "nvidia-smi -lmc（不得超过硬件最大频率）", "chip")
        top = int(cap.mem_clock_max or 14000)
        cur = int((self._cur or {}).get("clock_mem") or top)
        self.slider_mem = widgets.ValueSlider(1000, top, max(1000, min(top, cur)), " MHz", step=50)
        card.add(self.slider_mem)
        row = QHBoxLayout()
        row.setSpacing(8)
        note = QLabel(f"硬件最大 {top} MHz")
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        row.addWidget(note)
        row.addStretch(1)
        b1 = widgets.ActionButton("锁定显存", "Primary", "check")
        b1.clicked.connect(self._lock_mem)
        row.addWidget(b1)
        b2 = widgets.ActionButton("解除锁定", "Ghost", "refresh")
        b2.clicked.connect(self._unlock_mem)
        row.addWidget(b2)
        card.body.addLayout(row)
        return card

    def _lock_mem(self):
        v = self.slider_mem.value()
        ok, msg = tuning.lock_mem_clock(v, v)
        self._after(ok, msg)
        self.refresh_state()

    def _unlock_mem(self):
        ok, msg = tuning.reset_mem_clock()
        self._after(ok, msg)
        self.refresh_state()

    # ---------------------------------------------------------------- 不可用
    def _unavailable_card(self):
        cap = self.identity.cap
        card = widgets.Card("不可用的调节项", "逐项说明原因，不提供假按钮与假读数", "shield")
        items = [
            ("频率偏移（+MHz 超频）", cap.oc_reason or "NVAPI P-States 接口不可用"),
            ("温度上限写入", "NVIDIA 未公开温度上限写入接口，NVML/NVAPI 均无对应方法；"
                         "本软件不写入未验证结构体，仅提供温度监控与降频阈值。"),
            ("GPU 电压调节", "电压由驱动闭环控制，官方接口不提供写入；仅提供电压读数。"),
            ("显卡 BIOS 修改", "安全策略永久禁用：本软件不读写、不刷写显卡 BIOS。"),
        ]
        for name, reason in items:
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 5, 0, 5)
            lay.setSpacing(9)
            lay.addWidget(widgets.Icon("warn", 13, theme.MUTED))
            t = QLabel(name)
            t.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
            t.setFixedWidth(140)
            lay.addWidget(t)
            lay.addWidget(widgets.Badge("不可用", "idle"))
            r = QLabel(reason)
            r.setWordWrap(True)
            r.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
            lay.addWidget(r, 1)
            card.add(box)
        return card

    def _unavailable_label(self, text):
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setStyleSheet(f"color:{theme.WARN}; font-size:12px;")
        return lab

    # ---------------------------------------------------------------- 配置
    def _profile_card(self):
        card = widgets.Card("自定义配置", "保存 / 切换功耗与频率组合（写入本机配置文件）", "save")
        self.profile_list = QListWidget()
        self.profile_list.setFixedHeight(112)
        self.profile_list.setStyleSheet(f"""
            QListWidget {{ background:{theme.FIELD_BG}; border:1px solid {theme.BORDER}; border-radius:10px;
                           color:{theme.TEXT_DIM}; font-size:12px; padding:4px; }}
            QListWidget::item {{ padding:6px 8px; border-radius:6px; }}
            QListWidget::item:selected {{ background:rgba(37,208,240,0.14); color:{theme.TEXT}; }}
        """)
        card.add(self.profile_list)
        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("保存当前", "Primary", "save")
        b1.clicked.connect(self._save_profile)
        row.addWidget(b1)
        b2 = widgets.ActionButton("应用所选", "Ghost", "check")
        b2.clicked.connect(self._apply_profile)
        row.addWidget(b2)
        b3 = widgets.ActionButton("删除", "Ghost", "trash")
        b3.clicked.connect(self._delete_profile)
        row.addWidget(b3)
        row.addStretch(1)
        card.body.addLayout(row)
        self._reload_profiles()
        return card

    def _profiles(self):
        return self.cfg.get("profiles") or {}

    def _reload_profiles(self):
        self.profile_list.clear()
        data = self._profiles()
        for name, p in sorted(data.items()):
            item = QListWidgetItem(f"{name}    ·    功耗 {p.get('power')} W"
                                   f"    ·    核心 {p.get('core_hi')} MHz")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.profile_list.addItem(item)
        if not data:
            self.profile_list.addItem(QListWidgetItem("（暂无配置，点击“保存当前”创建）"))

    def _save_profile(self):
        name, ok = QInputDialog.getText(self, "保存配置", "配置名称：",
                                        text=f"配置 {len(self._profiles()) + 1}")
        if not ok or not name.strip():
            return
        name = name.strip()
        profiles = dict(self._profiles())
        profiles[name] = {
            "power": (self.slider_power.value() if hasattr(self, "slider_power")
                      else (self._cur or {}).get("power_limit")),
            "core_lo": self.slider_core_min.value(),
            "core_hi": self.slider_core_max.value(),
            "mem": self.slider_mem.value(),
            "created": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.cfg.set("profiles", profiles)
        self._reload_profiles()
        logbook.event("tune", f"保存配置：{name}", detail=str(profiles[name]))
        self.toast(f"已保存配置「{name}」", "ok")

    def _apply_profile(self):
        item = self.profile_list.currentItem()
        name = item.data(Qt.ItemDataRole.UserRole) if item else None
        p = self._profiles().get(name)
        if not p:
            self.toast("请先选择一个配置", "warn")
            return
        msgs, ok_all = [], True
        if p.get("power"):
            ok, m = tuning.set_power_limit(p["power"])
            ok_all = ok_all and ok
            msgs.append(m)
        if p.get("core_lo") and p.get("core_hi"):
            ok, m = tuning.lock_core_clock(p["core_lo"], p["core_hi"])
            ok_all = ok_all and ok
            msgs.append(m)
        if p.get("mem"):
            ok, m = tuning.lock_mem_clock(p["mem"], p["mem"])
            ok_all = ok_all and ok
            msgs.append(m)
        logbook.event("tune", f"应用配置：{name}", "info" if ok_all else "warn", "；".join(msgs))
        self._after(ok_all, f"应用「{name}」：" + "；".join(msgs))
        self.refresh_state()

    def _delete_profile(self):
        item = self.profile_list.currentItem()
        name = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not name:
            return
        profiles = dict(self._profiles())
        profiles.pop(name, None)
        self.cfg.set("profiles", profiles)
        self._reload_profiles()
        self.toast(f"已删除配置「{name}」", "info")

    # ---------------------------------------------------------------- 安全
    def _danger_card(self):
        card = widgets.Card("安全与恢复", "写入均带超时保护，失败可直接回退", "shield")
        note = QLabel("超频与降频由 NVIDIA 驱动执行，本软件不修改显卡 BIOS、不替换任何驱动文件。"
                      "若设置导致画面异常或系统不稳定，点击「一键恢复默认设置」即可恢复出厂功耗与自动频率；"
                      "驱动层自带功耗与温度保护，超出安全范围会自动降频。")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(note)
        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("一键恢复默认设置", "Danger", "refresh")
        b1.clicked.connect(self._restore)
        row.addWidget(b1)
        row.addStretch(1)
        b2 = widgets.ActionButton("查看调节日志", "Ghost", "disk")
        b2.clicked.connect(self._show_log)
        row.addWidget(b2)
        card.body.addLayout(row)
        return card

    def _restore(self):
        r = QMessageBox.question(
            self, "恢复默认设置",
            "将把功耗上限恢复到出厂值，并解除核心频率 / 显存频率锁定。\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        ok, msg = tuning.restore_defaults()
        self._after(ok, "恢复默认：" + msg)
        self.refresh_state()

    def _show_log(self):
        events = logbook.read_events(100, category="tune")
        lines = [f"{e.get('time', '')}  [{e.get('level', 'info')}]  {e.get('message', '')}"
                 for e in reversed(events)]
        TextViewerDialog(self.win, "显卡调节日志",
                         "\n".join(lines) or "暂无调节记录",
                         f"日志文件：{logbook.events_path()}").exec()

    # ---------------------------------------------------------------- 公共
    def _after(self, ok, msg):
        self.toast(msg, "ok" if ok else "danger", 5200 if not ok else 3400)
        if not ok:
            logbook.log(f"调节失败：{msg}", "warning")

    def on_show(self):
        self.refresh_state()
