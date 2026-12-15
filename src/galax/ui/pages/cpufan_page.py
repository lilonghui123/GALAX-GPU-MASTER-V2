"""CPU FAN 控制中心页面 —— GALAX CPU FAN MASTER

左侧：9 个风扇接口卡片（真实接口显示 RPM / 占空比 / 模式 / 温度源 / 状态）
右侧：模式切换、独立曲线编辑器、启停温度、滞后、方案导入导出、恢复主板默认
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QSizePolicy, QSlider,
                               QSpinBox, QVBoxLayout, QWidget)

from .. import theme
from ...core import cpufan as cf
from .base import BasePage


# ---------------------------------------------------------------- 曲线编辑器
class CurveEditor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.curve = [list(p) for p in cf.DEFAULT_CURVE]
        self._drag = -1
        self.setMinimumHeight(210)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.tmin, self.tmax = 20.0, 100.0

    def set_curve(self, curve):
        self.curve = [list(p) for p in curve]
        self.update()

    # -------------------------------------------------- 坐标换算
    def _plot(self):
        return QRect(44, 12, max(60, self.width() - 60), max(60, self.height() - 42))

    def _to_px(self, t, v):
        r = self._plot()
        x = r.left() + (t - self.tmin) / (self.tmax - self.tmin) * r.width()
        y = r.bottom() - v / 100.0 * r.height()
        return QPoint(int(x), int(y))

    def _to_val(self, pos):
        r = self._plot()
        t = self.tmin + (pos.x() - r.left()) / max(1, r.width()) * (self.tmax - self.tmin)
        v = (r.bottom() - pos.y()) / max(1, r.height()) * 100.0
        return max(self.tmin, min(self.tmax, t)), max(0.0, min(100.0, v))

    # -------------------------------------------------- 绘制
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._plot()
        p.fillRect(self.rect(), QColor(theme.FIELD_BG))
        grid = QPen(QColor(theme.ROW_LINE))
        grid.setWidth(1)
        p.setPen(grid)
        for t in range(20, 101, 10):
            x = self._to_px(t, 0).x()
            p.drawLine(x, r.top(), x, r.bottom())
            p.setPen(QPen(QColor(theme.MUTED)))
            p.setFont(QFont("Microsoft YaHei UI", 7))
            p.drawText(QRect(x - 16, r.bottom() + 2, 32, 14), Qt.AlignCenter, f"{t}°")
            p.setPen(grid)
        for v in range(0, 101, 20):
            y = self._to_px(self.tmin, v).y()
            p.drawLine(r.left(), y, r.right(), y)
            p.setPen(QPen(QColor(theme.MUTED)))
            p.drawText(QRect(2, y - 7, 38, 14), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
            p.setPen(grid)

        pts = sorted(self.curve, key=lambda q: q[0])
        path = QPainterPath()
        for i, (t, v) in enumerate(pts):
            pt = self._to_px(t, v)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        pen = QPen(QColor(theme.ACCENT))
        pen.setWidth(2)
        p.setPen(pen)
        p.drawPath(path)

        for i, (t, v) in enumerate(self.curve):
            pt = self._to_px(t, v)
            p.setBrush(QColor(theme.CARD))
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.drawEllipse(pt, 5, 5)
        p.setPen(QPen(QColor(theme.MUTED)))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        p.drawText(QRect(r.left(), r.top() - 10, r.width(), 12), Qt.AlignLeft,
                   "拖动节点 · 双击空白加点 · 右键删点")

    # -------------------------------------------------- 交互
    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        if e.button() == Qt.LeftButton:
            best, dist = -1, 12
            for i, (t, v) in enumerate(self.curve):
                d = (self._to_px(t, v) - pos).manhattanLength()
                if d < dist:
                    best, dist = i, d
            self._drag = best
            self.update()
        elif e.button() == Qt.RightButton:
            best, dist = -1, 14
            for i, (t, v) in enumerate(self.curve):
                d = (self._to_px(t, v) - pos).manhattanLength()
                if d < dist:
                    best, dist = i, d
            if best >= 0 and len(self.curve) > 2:
                self.curve.pop(best)
                self.changed.emit()
                self.update()

    def mouseDoubleClickEvent(self, e):
        t, v = self._to_val(e.position().toPoint())
        self.curve.append([round(t), round(v / 5) * 5])
        self.curve.sort(key=lambda q: q[0])
        self.changed.emit()
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag < 0:
            return
        t, v = self._to_val(e.position().toPoint())
        self.curve[self._drag] = [round(t), round(v / 5) * 5]
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _e):
        if self._drag >= 0:
            self.curve.sort(key=lambda q: q[0])
            self._drag = -1
            self.changed.emit()
            self.update()


# ---------------------------------------------------------------- 通道卡片
class ChannelCard(QFrame):
    clicked = Signal(str)

    def __init__(self, ch, parent=None):
        super().__init__(parent)
        self.key = ch.key
        self.selected = False
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(84)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(3)
        self.lb_name = QLabel(ch.label)
        self.lb_name.setStyleSheet("font-size:13px; font-weight:700;")
        self.lb_head = QLabel(ch.header)
        self.lb_head.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
        left.addWidget(self.lb_name)
        left.addWidget(self.lb_head)
        lay.addLayout(left, 1)

        mid = QVBoxLayout()
        mid.setSpacing(1)
        self.lb_rpm = QLabel("-- RPM")
        self.lb_rpm.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lb_rpm.setMinimumWidth(122)
        self.lb_rpm.setStyleSheet(f"color:{theme.ACCENT}; font-size:18px; font-weight:800;")
        self.lb_duty = QLabel("-- %")
        self.lb_duty.setAlignment(Qt.AlignRight)
        self.lb_duty.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11px;")
        mid.addWidget(self.lb_rpm)
        mid.addWidget(self.lb_duty)
        lay.addLayout(mid)

        right = QVBoxLayout()
        right.setSpacing(2)
        self.lb_mode = QLabel("AUTO")
        self.lb_mode.setAlignment(Qt.AlignRight)
        self.lb_mode.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11px;")
        self.lb_state = QLabel("待检测")
        self.lb_state.setAlignment(Qt.AlignRight)
        self.lb_state.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
        right.addWidget(self.lb_mode)
        right.addWidget(self.lb_state)
        lay.addLayout(right)

    def set_selected(self, on):
        self.selected = on
        self._restyle()

    def _restyle(self):
        if self.selected:
            self.setStyleSheet(
                f"QFrame#Card{{background:{theme.CARD_HI}; border:1px solid {theme.ACCENT};"
                f" border-radius:{theme.RADIUS}px;}}")
        else:
            self.setStyleSheet("")

    def mousePressEvent(self, _e):
        self.clicked.emit(self.key)

    def refresh(self, ch, supported):
        if not supported:
            self.lb_rpm.setText("—")
            self.lb_rpm.setStyleSheet(f"color:{theme.MUTED}; font-size:16px;")
            self.lb_duty.setText("不支持")
            self.lb_mode.setText("—")
            self.lb_state.setText("主板无此接口" if "没有这个风扇接口" in (ch.reason or "")
                                  else "驱动未就绪")
            self.lb_state.setStyleSheet(f"color:{theme.WARN}; font-size:10.5px;")
            self.lb_head.setText(ch.header)
            self.setToolTip(ch.reason or "主板无此接口")
            return
        self.lb_rpm.setStyleSheet(f"color:{theme.ACCENT}; font-size:18px; font-weight:800;")
        self.lb_rpm.setText(f"{ch.rpm:.0f} RPM")
        self.lb_duty.setText(f"{ch.duty:.0f}% · {ch.mode.upper()}")
        self.lb_mode.setText("CPU 温度" if ch.temp_source == "cpu" else "主板温度")
        self.lb_state.setText(ch.fault or ch.status)
        color = theme.OK if not ch.fault else theme.DANGER
        self.lb_state.setStyleSheet(f"color:{color}; font-size:10.5px;")
        self.setToolTip(f"{ch.header} · SuperIO 通道 {ch.sio_index}")


# ---------------------------------------------------------------- 页面
class CpuFanPage(BasePage):
    SUBTITLE = "GALAX CPU FAN MASTER · 主板风扇独立控制"

    def build(self):
        self.mgr = cf.manager()
        self.sel_key = "cpu1"
        self.cards = {}
        self._busy = False

        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel("GALAX CPU FAN MASTER")
        t.setStyleSheet("font-size:18px; font-weight:800;")
        sub = QLabel("主板风扇独立控制中心 · 与 GPU 风扇完全分离 · 数据来自 SuperIO 真实寄存器")
        sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        col.addWidget(t)
        col.addWidget(sub)
        head.addLayout(col)
        head.addStretch(1)
        self.badge_hw = QLabel("检测中")
        self.badge_hw.setStyleSheet(f"color:{theme.WARN}; font-size:11px;")
        head.addWidget(self.badge_hw)
        self.btn_all_default = QPushButton("一键恢复主板默认")
        self.btn_all_default.clicked.connect(self._restore_all)
        head.addWidget(self.btn_all_default)
        self.add(head)

        info = QFrame()
        info.setObjectName("Card")
        il = QHBoxLayout(info)
        il.setContentsMargins(14, 10, 14, 10)
        self.lb_chip = QLabel("芯片：检测中")
        self.lb_cpu = QLabel("CPU：--")
        self.lb_board = QLabel("主板：--")
        for w, mw in ((self.lb_chip, 220), (self.lb_cpu, 150), (self.lb_board, 150)):
            w.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
            w.setMinimumWidth(mw)
            w.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
            il.addWidget(w)
            il.addSpacing(18)
        il.addStretch(1)
        self.lb_note = QLabel("")
        self.lb_note.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        il.addWidget(self.lb_note)
        self.add(info)

        body = QHBoxLayout()
        body.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(8)
        ltitle = QLabel("CPU FAN 控制中心")
        ltitle.setStyleSheet("font-size:13px; font-weight:700;")
        left.addWidget(ltitle)
        for key, label, header, _idx in cf.CHANNEL_SLOTS:
            ch = self.mgr.channels[key]
            card = ChannelCard(ch)
            card.clicked.connect(self._select)
            self.cards[key] = card
            left.addWidget(card)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(360)
        body.addWidget(lw)

        body.addWidget(self._build_editor(), 1)
        self.add(body, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(int(cf.CPUFAN_POLL * 1000))
        self.timer.timeout.connect(self._poll)
        self.timer.start()
        QTimer.singleShot(120, self._boot)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._shutdown)

    def _shutdown(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self.mgr.stop()
        except Exception:
            pass

    # -------------------------------------------------- 右侧编辑区
    def _build_editor(self):
        panel = QFrame()
        panel.setObjectName("Card")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        self.lb_sel = QLabel("CPU FAN 1")
        self.lb_sel.setStyleSheet("font-size:15px; font-weight:800;")
        self.lb_hint = QLabel("")
        self.lb_hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.lb_hint.setWordWrap(True)
        lay.addWidget(self.lb_sel)
        lay.addWidget(self.lb_hint)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.mode_btns = {}
        for i, m in enumerate(cf.MODES):
            b = QPushButton(cf.MODE_LABELS[m])
            b.setCheckable(True)
            b.setMinimumHeight(34)
            b.clicked.connect(lambda _=False, mm=m: self._set_mode(mm))
            grid.addWidget(b, i // 4, i % 4)
            self.mode_btns[m] = b
        lay.addLayout(grid)

        self.editor = CurveEditor()
        self.editor.changed.connect(self._curve_changed)
        lay.addWidget(self.editor, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.sp_manual = QSpinBox()
        self.sp_manual.setRange(0, 100)
        self.sp_manual.setSuffix(" %")
        self.sp_manual.valueChanged.connect(self._manual_changed)
        row.addWidget(QLabel("手动占空比"))
        row.addWidget(self.sp_manual)

        self.cb_src = QComboBox()
        self.cb_src.addItem("CPU 温度", "cpu")
        self.cb_src.addItem("主板温度", "board")
        self.cb_src.currentIndexChanged.connect(self._src_changed)
        row.addWidget(QLabel("温度依据"))
        row.addWidget(self.cb_src)
        row.addStretch(1)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        self.sp_stop = QSpinBox()
        self.sp_stop.setRange(0, 90)
        self.sp_stop.setSuffix(" ℃")
        self.sp_start = QSpinBox()
        self.sp_start.setRange(10, 100)
        self.sp_start.setSuffix(" ℃")
        self.sp_hyst = QSpinBox()
        self.sp_hyst.setRange(0, 10)
        self.sp_hyst.setSuffix(" ℃")
        for lb, sp in (("停转温度", self.sp_stop), ("启动温度", self.sp_start), ("温度滞后", self.sp_hyst)):
            row2.addWidget(QLabel(lb))
            row2.addWidget(sp)
        for sp in (self.sp_stop, self.sp_start, self.sp_hyst):
            sp.valueChanged.connect(self._limits_changed)
        row2.addStretch(1)
        lay.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(8)
        self.btn_save = QPushButton("保存当前方案")
        self.btn_save.clicked.connect(self._save_profile)
        self.btn_import = QPushButton("导入配置")
        self.btn_import.clicked.connect(self._import_profile)
        self.btn_export = QPushButton("导出配置")
        self.btn_export.clicked.connect(self._export_profile)
        self.btn_default = QPushButton("恢复本接口默认")
        self.btn_default.clicked.connect(self._restore_one)
        for b in (self.btn_save, self.btn_import, self.btn_export, self.btn_default):
            row3.addWidget(b)
        row3.addStretch(1)
        lay.addLayout(row3)

        self.lb_tech = QLabel(
            "写入方式：SuperIO Control 寄存器（SetSoftware / SetDefault）· "
            "只对真实枚举到的通道开放 · 写入失败自动交还主板自动控制")
        self.lb_tech.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
        self.lb_tech.setWordWrap(True)
        lay.addWidget(self.lb_tech)
        return panel

    # -------------------------------------------------- 启动
    def _boot(self):
        ok = self.mgr.detect()
        self.badge_hw.setText("硬件链路就绪" if ok else "硬件链路不可用")
        self.badge_hw.setStyleSheet(
            f"color:{theme.OK if ok else theme.DANGER}; font-size:11px; font-weight:700;")
        self.lb_chip.setText(f"芯片：{self.mgr.backend.chip or '未识别'}")
        self.lb_note.setText("")
        self.lb_note.setVisible(False)
        if ok:
            self.toast("CPU FAN 控制中心已连接主板传感器", "ok")
        else:
            self.toast(self.mgr.backend.error or "主板风扇控制不可用", "warning", 6000)
        self._sync_panel()
        self._poll()

    def _poll(self):
        """在 GUI 线程里采样 + 控制，避免 pythonnet 跨线程问题"""
        if self.mgr.backend.ok:
            try:
                self.mgr.tick()
            except Exception as e:
                self.mgr.last_error = f"控制循环异常：{e}"
        self._refresh()

    # -------------------------------------------------- 刷新
    def _refresh(self):
        if self._busy:
            return
        self._busy = True
        try:
            self.lb_cpu.setText(f"CPU：{self.mgr.cpu_temp:.1f} ℃" if self.mgr.cpu_temp is not None
                                else "CPU：--")
            bt = self.mgr.board_temps
            self.lb_board.setText(f"主板：{max(bt.values()):.1f} ℃" if bt else "主板：--")
            for key, card in self.cards.items():
                ch = self.mgr.channels[key]
                card.refresh(ch, ch.supported)
                card.set_selected(key == self.sel_key)
            self._sync_panel()
        finally:
            self._busy = False

    def _sync_panel(self):
        ch = self.mgr.channels[self.sel_key]
        self.lb_sel.setText(f"{ch.label}  ·  {ch.header}")
        if not ch.supported:
            self.lb_hint.setText(ch.reason or "主板无此接口")
        else:
            self.lb_hint.setText(cf.MODE_HINT.get(ch.mode, ""))
        for m, b in self.mode_btns.items():
            b.setChecked(m == ch.mode)
            b.setEnabled(ch.supported)
        self.editor.setEnabled(ch.supported)
        self.editor.set_curve(cf.PRESET_CURVES.get(ch.mode, ch.curve)
                              if ch.mode in (cf.MODE_SILENT, cf.MODE_STANDARD,
                                             cf.MODE_PERFORMANCE, cf.MODE_FULL)
                              else ch.curve)
        for w, v in ((self.sp_manual, ch.manual_duty), (self.sp_stop, int(ch.stop_temp)),
                     (self.sp_start, int(ch.start_temp)), (self.sp_hyst, int(ch.hyst))):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.cb_src.blockSignals(True)
        self.cb_src.setCurrentIndex(0 if ch.temp_source == "cpu" else 1)
        self.cb_src.blockSignals(False)

    # -------------------------------------------------- 交互
    def _select(self, key):
        self.sel_key = key
        self._sync_panel()
        self._refresh()

    def _set_mode(self, mode):
        ch = self.mgr.channels[self.sel_key]
        if not ch.supported:
            self.toast(ch.reason, "warning")
            return
        self.mgr.set_mode(self.sel_key, mode)
        self._sync_panel()
        self.toast(f"{ch.label} 已切换：{cf.MODE_LABELS[mode]}", "ok")
        if self.sel_key == "cpu1":
            pass

    def _manual_changed(self, v):
        ch = self.mgr.channels[self.sel_key]
        if not ch.supported:
            return
        ch.manual_duty = int(v)
        if ch.mode != cf.MODE_MANUAL:
            self.mgr.set_mode(self.sel_key, cf.MODE_MANUAL)
        self.mgr.save_cfg()
        self._sync_panel()

    def _curve_changed(self):
        ch = self.mgr.channels[self.sel_key]
        if not ch.supported:
            return
        ch.curve = [list(p) for p in self.editor.curve]
        if ch.mode not in (cf.MODE_CUSTOM,):
            self.mgr.set_mode(self.sel_key, cf.MODE_CUSTOM)
        ch._last_applied = None
        self.mgr.save_cfg()
        self._sync_panel()

    def _limits_changed(self):
        ch = self.mgr.channels[self.sel_key]
        ch.stop_temp = float(self.sp_stop.value())
        ch.start_temp = float(self.sp_start.value())
        ch.hyst = float(self.sp_hyst.value())
        self.mgr.save_cfg()

    def _src_changed(self):
        ch = self.mgr.channels[self.sel_key]
        ch.temp_source = self.cb_src.currentData()
        self.mgr.save_cfg()

    # -------------------------------------------------- 方案
    def _restore_one(self):
        ch = self.mgr.channels[self.sel_key]
        if not ch.supported:
            return
        ok, err = self.mgr.backend.restore_default(ch.sio_index)
        ch._last_applied = "auto"
        ch.mode = cf.MODE_AUTO
        self.mgr.save_cfg()
        self.toast(f"{ch.label} 已恢复主板默认" if ok else err, "ok" if ok else "danger")

    def _restore_all(self):
        self.mgr.restore_all()
        self.toast("所有接口已交还主板 BIOS 自动控制", "ok")
        self._sync_panel()
        self._refresh()

    def _save_profile(self):
        d = QFileDialog.getSaveFileName(self, "保存风扇方案", os.path.join(cf.profiles_dir(), "cpufan.json"),
                                        "JSON 配置 (*.json)")
        if not d or not d[0]:
            return
        try:
            self.mgr.export_profile(d[0])
            self.toast("方案已保存", "ok")
        except Exception as e:
            self.toast(f"保存失败：{e}", "danger")

    def _export_profile(self):
        self._save_profile()

    def _import_profile(self):
        f, _ = QFileDialog.getOpenFileName(self, "导入风扇方案", cf.profiles_dir(), "JSON 配置 (*.json)")
        if not f:
            return
        try:
            n = self.mgr.import_profile(f)
            self.toast(f"已导入 {n} 个接口配置", "ok")
            self._sync_panel()
        except Exception as e:
            self.toast(f"导入失败：{e}", "danger")

    # -------------------------------------------------- 生命周期
    def on_show(self):
        self._refresh()

    def on_sample(self, s):
        pass

    def closeEvent(self, e):
        try:
            self.timer.stop()
        except Exception:
            pass
        super().closeEvent(e)