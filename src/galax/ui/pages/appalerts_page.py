"""异常报警：活跃报警、历史记录与六类阈值设置"""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

from ...core.appmon.alerts import METRIC_LABEL, METRIC_UNIT
from .. import theme, widgets
from . import appmon_common as C
from .base import BasePage

RULES = [("cpu", "CPU 占用", "%", 1, 100, 85, 0, 3600),
         ("gpu", "GPU 占用", "%", 1, 100, 95, 0, 3600),
         ("mem", "内存占用", "MB", 64, 65536, 4096, 0, 3600),
         ("vram", "显存占用", "MB", 64, 32768, 4096, 0, 3600),
         ("net", "网络吞吐", "MB/s", 1, 2000, 50, 0, 3600),
         ("hung", "无响应", "秒", 1, 600, 10, 0, 3600)]


class AppAlertsPage(BasePage):
    SUBTITLE = "持续超过阈值才报警（带冷却），避免瞬时尖峰刷屏"

    def build(self):
        self.rows = {}

        head = QHBoxLayout()
        head.setSpacing(10)
        self.badge_live = widgets.Badge("活跃 0", "idle")
        head.addWidget(self.badge_live)
        head.addStretch(1)
        self.toggle_notify = widgets.ToggleSwitch(True)
        self.toggle_notify.toggled.connect(self._save_notify)
        head.addWidget(QLabel("弹窗提醒"))
        head.addWidget(self.toggle_notify)
        self.btn_alerts = widgets.ActionButton("阈值在下方设置", "Ghost", "sliders")
        self.btn_alerts.clicked.connect(lambda: self.scroll.ensureWidgetVisible(self.card_rules))
        head.addWidget(self.btn_alerts)
        self.btn_clear = widgets.ActionButton("清空报警记录", "Ghost", "trash")
        self.btn_clear.clicked.connect(self._clear)
        head.addWidget(self.btn_clear)
        self.add(head)

        # ---------------------------------------------------------- 活跃
        self.card_live = widgets.Card("当前活跃报警", "条件仍然成立的报警会一直留在列表中", icon="warn")
        self.live_box = QVBoxLayout()
        self.live_box.setSpacing(6)
        self.card_live.add(self.live_box)
        self.live_empty = C.hint("暂无活跃报警，所有应用都在阈值内。", theme.OK)
        self.live_box.addWidget(self.live_empty)
        self.add(self.card_live)

        # ---------------------------------------------------------- 阈值
        self.card_rules = widgets.Card("报警阈值", "只有同时满足「数值」与「持续时间」才会记录并提示", icon="sliders")
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel(""), 0, 0)
        for col, text in enumerate(("监控项", "启用", "阈值", "持续", "")):
            lab = QLabel(text)
            lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
            grid.addWidget(lab, 0, col + 1)
        cfg = self.win.amon.cfg
        for i, (key, label, unit, lo, hi, dv, slo, shi) in enumerate(RULES):
            rule = cfg.alert(key)
            name = QLabel(label)
            name.setStyleSheet(f"color:{theme.TEXT}; font-size:12.5px;")
            grid.addWidget(name, i + 1, 1)

            tg = widgets.ToggleSwitch(bool(rule.get("enabled", True)))
            grid.addWidget(tg, i + 1, 2)

            val = QSpinBox()
            val.setRange(lo, hi)
            val.setValue(int(rule.get("value", dv)))
            val.setSuffix(" " + unit)
            val.setFixedWidth(134)
            grid.addWidget(val, i + 1, 3)

            sec = QSpinBox()
            sec.setRange(slo, shi)
            sec.setValue(int(rule.get("seconds", 10)))
            sec.setSuffix(" 秒")
            sec.setFixedWidth(112)
            grid.addWidget(sec, i + 1, 4)

            hint = C.hint("")
            hint.setText(f"持续 {sec.value()} 秒以上才记录，冷却 5 分钟")
            grid.addWidget(hint, i + 1, 5)
            self.rows[key] = (tg, val, sec, hint)
            tg.toggled.connect(lambda on, k=key: self._save_rule(k))
            val.valueChanged.connect(lambda _v, k=key: self._save_rule(k))
            sec.valueChanged.connect(lambda _v, k=key: self._save_rule(k))
        grid.setColumnStretch(1, 0)
        grid.setColumnStretch(5, 1)
        self.card_rules.add(grid)
        self.card_rules.add(C.hint("阈值保存在 appmon.json。显存余量低于总量 3%（且小于 512 MB）持续 15 秒也会报警，"
                                   "该规则固定开启。"))
        self.add(self.card_rules)

        # ---------------------------------------------------------- 历史
        self.card_hist = widgets.Card("报警历史", "最近 300 条，写入本地 alerts.jsonl", icon="bell")
        self.table = C.make_table(["时间", "应用", "监控项", "数值", "级别", "说明"],
                                  [124, 150, 90, 96, 66, None], stretch_col=5, row_h=30)
        self.table.setMinimumHeight(260)
        self.card_hist.add(self.table)
        self.empty_hist = C.hint("还没有报警记录。触发任意阈值后会写入这里，最多保留 300 条。")
        self.card_hist.add(self.empty_hist)
        self.add(self.card_hist, 1)

        self.toggle_notify.setChecked(bool(cfg.get("notify_tray", True)))
        self._refresh()
        t = QTimer(self)
        t.timeout.connect(self._refresh)
        t.start(2000)

    def on_show(self):
        self._refresh()

    # ------------------------------------------------------------------
    def _save_notify(self, on):
        self.win.amon.cfg.set("notify_tray", bool(on))

    def _save_rule(self, key):
        tg, val, sec, hint = self.rows[key]
        alerts = self.win.amon.cfg.data.setdefault("alerts", {})
        rule = alerts.setdefault(key, {})
        rule["enabled"] = tg.isChecked()
        rule["value"] = val.value()
        rule["seconds"] = sec.value()
        self.win.amon.cfg.set("alerts", alerts)
        hint.setText("已保存" if tg.isChecked() else "已关闭")
        hint.setStyleSheet(f"color:{theme.OK if tg.isChecked() else theme.MUTED}; font-size:11px;")

    def _clear(self):
        self.win.amon.history.clear_alerts()
        self._refresh()
        self.toast("报警记录已清空", "ok")

    def _refresh(self):
        # 活跃报警：读取引擎内部计时（只用于展示已持续多久）
        engine = self.win.amon.engine
        now = time.time()
        active = []
        for (exe, metric), start in list(engine._since.items()):
            if metric == "vram_low":
                continue
            rule = self.win.amon.cfg.alert(metric)
            if not rule.get("enabled", True):
                continue
            elapsed = now - start
            if elapsed < float(rule.get("seconds", 0)):
                continue
            active.append((exe, metric, elapsed))
        active.sort(key=lambda x: -x[2])
        self.badge_live.set_kind("danger" if active else "ok",
                                 f"活跃 {len(active)}" if active else "一切正常")

        while self.live_box.count():
            item = self.live_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not active:
            self.live_box.addWidget(C.hint("暂无活跃报警，所有应用都在阈值内。", theme.OK))
        else:
            for exe, metric, elapsed in active[:8]:
                app = self.win.amon.app_by_exe(exe)
                name = app.name if app else exe
                lab = QLabel(f"{name} · {METRIC_LABEL.get(metric, metric)} 已持续 {C.fmt_dur(elapsed)}")
                lab.setStyleSheet(
                    f"color:{theme.WARN}; background:rgba(255,176,32,0.10);"
                    "border:1px solid rgba(255,176,32,0.28); border-radius:8px;"
                    "padding:7px 10px; font-size:12px;")
                self.live_box.addWidget(lab)

        hist = self.win.amon.history.alerts(300)
        rows = []
        for ts, exe, name, metric, value, level, message in hist:
            unit = METRIC_UNIT.get(metric, "")
            val = "--" if value is None else (f"{value:.0f}{unit}" if isinstance(value, (int, float))
                                              else str(value))
            rows.append([C.fmt_time(ts), name or exe, METRIC_LABEL.get(metric, metric),
                         val, "严重" if level == "danger" else "警告", message])
        colors = {}
        for i, (_ts, _exe, _n, _m, _v, level, _msg) in enumerate(hist):
            colors[i] = {4: C.level_color(level), 5: theme.TEXT_DIM}
        C.update_table(self.table, rows, lambda i: colors.get(i, {}))
        self.empty_hist.setVisible(not rows)
