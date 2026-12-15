"""GALAX 智能风扇控制中心：七种模式、可拖动曲线、真实 NVML 写入"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

from ...core import fancontrol as fcmod
from ...core import privilege
from .. import theme, widgets
from .base import BasePage

MODE_HINT = {
    fcmod.MODE_AUTO: "由驱动按温度自动调速，本软件不写入",
    fcmod.MODE_ULTRA: "≤48℃ 交还驱动自动（VBIOS 停转 0 RPM），≥56℃ 收回按 30% 起步，≥80℃ 立即 100%",
    fcmod.MODE_SILENT: "降到最低噪音：低负载低速，高温自动提速",
    fcmod.MODE_PERFORMANCE: "优先散热：更早提速，高负载额外加码",
    fcmod.MODE_MAX: "风扇 100% 全速运行",
    fcmod.MODE_MANUAL: "固定占空比，按你的设置运行",
    fcmod.MODE_CUSTOM: "按下方曲线随温度变速",
    fcmod.MODE_ZERO: "低温停转，达到启动温度再转",
}


class CurveEditor(QWidget):
    """可拖动风扇曲线编辑器：拖动圆点、双击加点、右键删点"""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(300)
        self.setMouseTracking(True)
        self.points = [list(p) for p in fcmod.DEFAULT_CURVE]
        self.temp_range = (20, 95)
        self.pct_range = (0, 100)
        self.drag = -1
        self.hover = -1
        self.cur_temp = None
        self.cur_pct = None
        self.editable = True
        self.setCursor(Qt.CursorShape.CrossCursor)
        f = QFont("Consolas")
        f.setPointSize(8)
        self._mono = f
        f2 = QFont("Microsoft YaHei UI")
        f2.setPointSize(8)
        self._ui = f2

    # ---------------------------------------------------------------- 数据
    def set_points(self, pts):
        self.points = sorted(([int(t), int(p)] for t, p in pts), key=lambda x: x[0])
        self.update()

    def points_copy(self):
        return [list(p) for p in sorted(self.points, key=lambda x: x[0])]

    def set_editable(self, on):
        self.editable = on
        self.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ForbiddenCursor)
        self.update()

    def set_operating(self, temp, pct):
        self.cur_temp = temp
        self.cur_pct = pct
        self.update()

    # ---------------------------------------------------------------- 坐标
    def _plot(self):
        return QRectF(46, 14, max(10, self.width() - 62), max(10, self.height() - 44))

    def _to_px(self, t, p):
        r = self._plot()
        x = r.left() + (t - self.temp_range[0]) / (self.temp_range[1] - self.temp_range[0]) * r.width()
        y = r.bottom() - (p - self.pct_range[0]) / (self.pct_range[1] - self.pct_range[0]) * r.height()
        return QPointF(x, y)

    def _to_data(self, pos):
        r = self._plot()
        t = self.temp_range[0] + (pos.x() - r.left()) / r.width() * (self.temp_range[1] - self.temp_range[0])
        p = self.pct_range[0] + (r.bottom() - pos.y()) / r.height() * (self.pct_range[1] - self.pct_range[0])
        return t, p

    def _nearest(self, pos, radius=11):
        best, dist = -1, 1e9
        for i, (t, p) in enumerate(self.points):
            d = (self._to_px(t, p) - pos).manhattanLength()
            if d < dist:
                best, dist = i, d
        return best if dist <= radius else -1

    # ---------------------------------------------------------------- 交互
    def mousePressEvent(self, e):
        if not self.editable:
            return
        pos = e.position()
        if e.button() == Qt.MouseButton.LeftButton:
            i = self._nearest(pos)
            if i >= 0:
                self.drag = i
            else:
                t, p = self._to_data(pos)
                t = max(self.temp_range[0] + 1, min(self.temp_range[1] - 1, t))
                p = max(0, min(100, p))
                self.points.append([int(round(t)), int(round(p))])
                self.points.sort(key=lambda x: x[0])
                self.drag = next(j for j, q in enumerate(self.points) if q[0] == int(round(t)))
                self.changed.emit()
                self.update()
        elif e.button() == Qt.MouseButton.RightButton:
            i = self._nearest(pos)
            if i >= 0 and len(self.points) > 3:
                self.points.pop(i)
                self.drag = -1
                self.changed.emit()
                self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.drag >= 0:
            t, p = self._to_data(pos)
            pts = self.points
            lo = pts[self.drag - 1][0] + 1 if self.drag > 0 else self.temp_range[0]
            hi = pts[self.drag + 1][0] - 1 if self.drag < len(pts) - 1 else self.temp_range[1]
            pts[self.drag][0] = int(round(max(lo, min(hi, t))))
            pts[self.drag][1] = int(round(max(0, min(100, p))))
            self.update()
        else:
            i = self._nearest(pos)
            if i != self.hover:
                self.hover = i
                self.update()

    def mouseReleaseEvent(self, e):
        if self.drag >= 0:
            self.points.sort(key=lambda x: x[0])
            self.drag = -1
            self.changed.emit()
            self.update()

    def mouseDoubleClickEvent(self, e):
        if not self.editable:
            return
        i = self._nearest(e.position())
        if i >= 0 and len(self.points) > 3:
            self.points.pop(i)
            self.changed.emit()
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    # ---------------------------------------------------------------- 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self._plot()

        # 底色
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.FIELD_BG))
        p.drawRoundedRect(r.adjusted(-6, -6, 6, 6), 8, 8)

        # 网格
        p.setFont(self._mono)
        for t in range(self.temp_range[0], self.temp_range[1] + 1, 10):
            x = self._to_px(t, 0).x()
            p.setPen(QPen(QColor(theme.ROW_LINE), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(x - 18, r.bottom() + 6, 36, 14),
                       Qt.AlignmentFlag.AlignCenter, f"{t}°")
        for v in range(0, 101, 20):
            y = self._to_px(self.temp_range[0], v).y()
            p.setPen(QPen(QColor(theme.ROW_LINE), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(4, y - 8, 36, 16),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{v}%")

        # 曲线与填充
        pts = sorted(self.points, key=lambda x: x[0])
        if len(pts) >= 2:
            path = QPainterPath()
            first = self._to_px(pts[0][0], pts[0][1])
            path.moveTo(first)
            for t, v in pts[1:]:
                path.lineTo(self._to_px(t, v))
            area = QPainterPath(path)
            area.lineTo(self._to_px(pts[-1][0], 0))
            area.lineTo(self._to_px(pts[0][0], 0))
            area.closeSubpath()
            grad = QLinearGradient(0, r.top(), 0, r.bottom())
            grad.setColorAt(0, QColor(37, 208, 240, 16))
            grad.setColorAt(1, QColor(139, 92, 246, 2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawPath(area)

            pen = QPen(QColor(theme.ACCENT), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        # 工作点
        if self.cur_temp is not None and self.cur_pct is not None:
            cp = self._to_px(self.cur_temp, self.cur_pct)
            p.setPen(QPen(QColor(139, 92, 246, 120), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(cp.x(), r.top()), QPointF(cp.x(), r.bottom()))
            p.drawLine(QPointF(r.left(), cp.y()), QPointF(r.right(), cp.y()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.VIOLET))
            p.drawEllipse(cp, 5, 5)

        # 控制点
        for i, (t, v) in enumerate(pts):
            pos = self._to_px(t, v)
            active = (i == self.drag or i == self.hover)
            p.setPen(QPen(QColor(theme.BORDER), 2))
            p.setBrush(QColor(theme.ACCENT if active else theme.CARD_HI))
            p.drawEllipse(pos, 6.5 if active else 5, 6.5 if active else 5)
            p.setPen(QPen(QColor(theme.ACCENT), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(pos, 6.5 if active else 5, 6.5 if active else 5)
            if active:
                p.setFont(self._mono)
                txt = f"{int(t)}°C · {int(v)}%"
                fm = p.fontMetrics()
                w = fm.horizontalAdvance(txt) + 12
                box = QRectF(pos.x() - w / 2, pos.y() - 30, w, 20)
                box.moveLeft(max(r.left(), min(box.left(), r.right() - w)))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(12, 16, 24, 235))
                p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor(theme.TEXT))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt)

        if not self.editable:
            p.setPen(QColor(theme.WARN))
            p.setFont(self._ui)
            msg = ("需要管理员权限才能编辑并写入"
                   if not privilege.is_admin() else "切换到「自定义曲线 / 零转速」模式后可编辑")
            p.drawText(r.adjusted(0, 0, 0, -10), Qt.AlignmentFlag.AlignCenter, msg)


_ACTIVE_QSS = ("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
               "stop:0 #17A9C8, stop:1 #7C55E8); color:#FFFFFF; border:none;"
               "border-radius:9px; font-size:12.5px; font-weight:600;}")


def _set_btn_kind(btn, kind):
    """模式按钮的选中态：直接用局部样式，保证选中项一眼可辨"""
    if kind == "Primary":
        btn.setStyleSheet(_ACTIVE_QSS)
    else:
        btn.setStyleSheet("")
    btn.update()


class FanPage(BasePage):
    SUBTITLE = "七种风扇模式 + 可拖动曲线，全部通过 NVML 官方接口写入真实硬件"

    def build(self):
        self.mgr = fcmod.get_manager()
        self._syncing = False
        self._build_hero()
        self._build_main()
        self._build_history()
        self.mgr.subscribe(self._on_manager)
        self._sync_from_manager()
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 顶部
    def _build_hero(self):
        card = widgets.Card(padding=18)
        lay = QHBoxLayout()
        lay.setSpacing(16)

        def metric(title, unit, accent):
            col = QVBoxLayout()
            col.setSpacing(2)
            t = QLabel(title)
            t.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            col.addWidget(t)
            row = QHBoxLayout()
            row.setSpacing(3)
            v = QLabel("--")
            f = QFont("Consolas")
            f.setPointSize(27)
            f.setBold(True)
            v.setFont(f)
            v.setStyleSheet(f"color:{accent};")
            row.addWidget(v)
            u = QLabel(unit)
            u.setStyleSheet(f"color:{theme.MUTED}; font-size:12px; padding-bottom:6px;")
            row.addWidget(u, 0, Qt.AlignmentFlag.AlignBottom)
            row.addStretch(1)
            col.addLayout(row)
            return col, v

        c1, self.lbl_temp = metric("GPU 温度", "°C", theme.TEXT)
        lay.addLayout(c1, 1)
        lay.addWidget(self._vline())
        c2, self.lbl_pct = metric("风扇占空比", "%", theme.ACCENT)
        lay.addLayout(c2, 1)
        lay.addWidget(self._vline())
        c3, self.lbl_rpm = metric("风扇转速", "RPM", theme.TEXT_DIM)
        lay.addLayout(c3, 1)
        lay.addWidget(self._vline())

        info = QVBoxLayout()
        info.setSpacing(0)
        self.kv_fans = widgets.KeyValueRow("风扇数量", "--", mono=True)
        self.kv_mode = widgets.KeyValueRow("当前模式", "自动模式", mono=True)
        self.kv_state = widgets.KeyValueRow("运行状态", "--", mono=True)
        for w in (self.kv_fans, self.kv_mode, self.kv_state):
            info.addWidget(w)
        lay.addLayout(info, 2)

        self.badge = widgets.Badge("检测中", "idle")
        self.badge.setFixedHeight(24)
        lay.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)

        card.body.addLayout(lay)
        self.add(card)

        if not privilege.is_admin():
            bar = widgets.Card(padding=10)
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(widgets.Icon("shield", 15, theme.WARN))
            txt = QLabel("当前为标准权限：风扇写入会被驱动以 NO_PERMISSION 拒绝，"
                         "模式切换与曲线只会保存设置、无法下发硬件。")
            txt.setWordWrap(True)
            txt.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
            row.addWidget(txt, 1)
            b = widgets.ActionButton("以管理员权限重启", "Primary", "shield")
            b.clicked.connect(self._elevate)
            row.addWidget(b)
            bar.body.addLayout(row)
            self.add(bar)

    def _vline(self):
        w = QWidget()
        w.setFixedWidth(1)
        w.setStyleSheet(f"background:{theme.BORDER};")
        return w

    # ---------------------------------------------------------------- 主体
    def _build_main(self):
        grid = QGridLayout()
        grid.setSpacing(12)

        # 曲线编辑器
        left = widgets.Card("自定义风扇曲线", "拖动节点调整；空白处双击加点，右键删除（至少保留 3 点）", "chart")
        self.curve = CurveEditor()
        self.curve.set_points(self.mgr.curve)
        self.curve.changed.connect(self._curve_changed)
        left.add(self.curve, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.lbl_curve = QLabel("工作点：--")
        self.lbl_curve.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        row.addWidget(self.lbl_curve)
        row.addStretch(1)
        b_reset = widgets.ActionButton("参考曲线", "Ghost", "refresh")
        b_reset.clicked.connect(self._reset_curve)
        row.addWidget(b_reset)
        left.body.addLayout(row)

        # 右侧：状态 + 安全设置
        right = widgets.Card("风扇状态与温度保护", "参数写入显卡后才生效，界面不代填假值", "bell")
        self.right_box = QVBoxLayout()
        self.right_box.setSpacing(8)
        right.body.addLayout(self.right_box)

        self.kv_rpm_src = widgets.KeyValueRow("RPM 传感器", "检测中", mono=False)
        self.kv_policy = widgets.KeyValueRow("驱动策略", "--", mono=True)
        for w in (self.kv_rpm_src, self.kv_policy):
            self.right_box.addWidget(w)

        self.right_box.addWidget(widgets.Divider())

        def slider_row(title, tip, mn, mx, val, unit="", step=1):
            box = QVBoxLayout()
            box.setSpacing(2)
            t = QLabel(title)
            t.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
            box.addWidget(t)
            s = widgets.ValueSlider(mn, mx, val, unit, step)
            box.addWidget(s)
            if tip:
                h = QLabel(tip)
                h.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
                h.setWordWrap(True)
                box.addWidget(h)
            return box, s

        b1, self.sl_start = slider_row("风扇启动温度", "达到该温度开始转（零转速模式）",
                                       40, 80, self.mgr.start_temp, " °C")
        b2, self.sl_stop = slider_row("风扇停止温度", "低于该温度停转，需硬件支持零转速",
                                      30, 70, self.mgr.stop_temp, " °C")
        b3, self.sl_boost = slider_row("过温保护阈值", "达到该温度无条件 100%，优先保护硬件",
                                       70, 90, self.mgr.boost_temp, " °C")
        b4, self.sl_hyst = slider_row("温度滞后 / 转速步进", "目标变化小于该值时不写硬件，避免频繁变速",
                                      1, 15, self.mgr.hysteresis, " %")
        b5, self.sl_int = slider_row("响应间隔", "两次写入的最小间隔，越小越灵敏",
                                     1, 10, int(self.mgr.interval), " s")
        for b in (b1, b2, b3, b4, b5):
            self.right_box.addLayout(b)

        self.sl_start.valueChanged.connect(lambda v: self._set_opt("start_temp", v))
        self.sl_stop.valueChanged.connect(lambda v: self._set_opt("stop_temp", v))
        self.sl_boost.valueChanged.connect(lambda v: self._set_opt("boost_temp", v))
        self.sl_hyst.valueChanged.connect(lambda v: self._set_opt("hysteresis", v))
        self.sl_int.valueChanged.connect(lambda v: self._set_opt("interval", float(v)))

        self.right_box.addWidget(widgets.Divider())
        b_zero = widgets.ActionButton("检测零转速支持（实测 0%）", "Ghost", "refresh")
        b_zero.clicked.connect(self._probe_zero)
        self.right_box.addWidget(b_zero)
        self.lbl_zero = QLabel("零转速未检测")
        self.lbl_zero.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
        self.lbl_zero.setWordWrap(True)
        self.right_box.addWidget(self.lbl_zero)

        grid.addWidget(left, 0, 0)
        grid.addWidget(right, 0, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.add(grid)

        self._build_modes()
        self._build_profiles()

    # ---------------------------------------------------------------- 模式
    def _build_modes(self):
        card = widgets.Card("风扇工作模式", "点击即下发到显卡；失败会立即恢复原厂自动控制", "fan")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.mode_btns = {}
        for key in fcmod.MODES:
            b = widgets.ActionButton(fcmod.MODE_LABELS[key], "Ghost")
            b.setCheckable(True)
            b.setMinimumHeight(34)
            b.clicked.connect(lambda _=False, k=key: self._select_mode(k))
            row.addWidget(b, 1)
            self.mode_btns[key] = b
        card.body.addLayout(row)

        hint = QLabel("")
        hint.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.mode_hint = hint
        card.body.addWidget(hint)

        # 手动 / 双风扇
        mrow = QHBoxLayout()
        mrow.setSpacing(12)
        mbox = QVBoxLayout()
        mbox.setSpacing(3)
        t = QLabel("手动转速")
        t.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
        mbox.addWidget(t)
        self.sl_manual = widgets.ValueSlider(0, 100, self.mgr.manual, " %")
        self.sl_manual.valueChanged.connect(self._manual_changed)
        mbox.addWidget(self.sl_manual)
        mrow.addLayout(mbox, 3)

        ind = QVBoxLayout()
        ind.setSpacing(3)
        t2 = QLabel("双风扇独立控制")
        t2.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
        ind.addWidget(t2)
        self.sw_ind = widgets.ToggleSwitch(self.mgr.independent)
        self.sw_ind.toggled.connect(self._toggle_independent)
        ind.addWidget(self.sw_ind)
        self.lbl_ind = QLabel("关闭时两个风扇使用同一目标转速")
        self.lbl_ind.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px;")
        ind.addWidget(self.lbl_ind)
        mrow.addLayout(ind, 2)
        card.body.addLayout(mrow)

        self.per_fan_box = QHBoxLayout()
        self.per_fan_box.setSpacing(10)
        card.body.addLayout(self.per_fan_box)
        self._rebuild_per_fan()
        self.add(card)

    def _rebuild_per_fan(self):
        while self.per_fan_box.count():
            it = self.per_fan_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.per_fan_sliders = {}
        if not self.mgr.independent:
            return
        fans = max(2, self.mgr.ctl.fan_count() or 2)
        for f in range(fans):
            box = QVBoxLayout()
            box.setSpacing(2)
            t = QLabel(f"风扇 {f + 1}")
            t.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11px;")
            box.addWidget(t)
            s = widgets.ValueSlider(0, 100, self.mgr.per_fan.get(f, self.mgr.manual), " %")
            s.valueChanged.connect(lambda v, idx=f: self._per_fan_changed(idx, v))
            box.addWidget(s)
            self.per_fan_sliders[f] = s
            holder = QWidget()
            holder.setLayout(box)
            self.per_fan_box.addWidget(holder, 1)

    # ---------------------------------------------------------------- 方案
    def _build_profiles(self):
        card = widgets.Card("配置方案与恢复", "保存多套策略，可开机自动加载", "shield")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText("方案名称，例如：夜间静音")
        row.addWidget(self.edit_name, 2)
        b_save = widgets.ActionButton("保存方案", "Ghost", "download")
        b_save.clicked.connect(self._save_profile)
        row.addWidget(b_save)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(160)
        row.addWidget(self.combo, 1)
        b_load = widgets.ActionButton("加载", "Ghost", "check")
        b_load.clicked.connect(self._load_profile)
        row.addWidget(b_load)
        b_del = widgets.ActionButton("删除", "Ghost", "trash")
        b_del.clicked.connect(self._delete_profile)
        row.addWidget(b_del)
        card.body.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        self.sw_autoload = widgets.ToggleSwitch(self.mgr.autoload)
        self.sw_autoload.toggled.connect(self._toggle_autoload)
        row2.addWidget(self.sw_autoload)
        lab = QLabel("开机启动时自动应用上次保存的风扇配置（需管理员权限才会写入）")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lab.setWordWrap(True)
        row2.addWidget(lab, 1)
        b_factory = widgets.ActionButton("恢复原厂风扇控制", "Danger", "refresh")
        b_factory.clicked.connect(self._restore_factory)
        row2.addWidget(b_factory)
        card.body.addLayout(row2)
        self.add(card)
        self._refresh_profiles()

    # ---------------------------------------------------------------- 历史
    def _build_history(self):
        card = widgets.Card("温度与转速历史", "两条曲线均来自本次运行的真实采样", "chart")
        self.chart = widgets.LineChart([("temp", "温度 °C"), ("fan", "转速 %")],
                                       y_range=(0, 100), show_legend=True)
        self.chart.setMinimumHeight(200)
        card.add(self.chart, 1)
        self.stat_line = QLabel("采样中…")
        self.stat_line.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        card.add(self.stat_line)
        self.add(card)

    # ---------------------------------------------------------------- 交互
    def _elevate(self):
        if privilege.relaunch_as_admin():
            QTimer.singleShot(400, self.win.close)
        else:
            self.toast("提权请求被取消或失败", "warning")

    def _select_mode(self, key):
        if key == fcmod.MODE_ZERO and not self.mgr.zero_supported:
            if not privilege.is_admin():
                self.toast("零转速需要管理员权限并先实测（会真实写入 0%）", "warning")
                self._sync_from_manager()
                return
            self.toast("先实测零转速支持（写入 0% 并回读）…", "info")
            ok, msg = self.mgr.ctl.probe_zero_rpm()
            self.mgr.zero_supported = ok
            self.mgr.zero_probe = msg
            self.mgr.save_config()
            if not ok:
                self.lbl_zero.setText("零转速不可用：" + msg)
                self.lbl_zero.setStyleSheet(f"color:{theme.WARN}; font-size:10.5px;")
                self.toast("硬件不支持零转速：" + msg, "warning")
                self._sync_from_manager()
                return
        ok, msg = self.mgr.set_mode(key)
        if ok:
            self.toast(f"已切换到{fcmod.MODE_LABELS[key]}", "ok")
            if key != fcmod.MODE_AUTO:
                self.mgr.force_apply()
        else:
            self.toast(f"切换失败：{msg}", "danger")
        self._sync_from_manager()

    def _manual_changed(self, v):
        if self._syncing:
            return
        self.mgr.manual = int(v)
        self.mgr.save_config()
        if self.mgr.mode == fcmod.MODE_MANUAL:
            self.mgr.force_apply()

    def _per_fan_changed(self, fan, v):
        if self._syncing:
            return
        self.mgr.per_fan[fan] = int(v)
        self.mgr.save_config()
        if self.mgr.mode == fcmod.MODE_MANUAL and self.mgr.independent:
            self.mgr.force_apply()

    def _toggle_independent(self, on):
        if self._syncing:
            return
        self.mgr.independent = bool(on)
        self.mgr.save_config()
        self._rebuild_per_fan()
        self.lbl_ind.setText("已开启：两个风扇可分别设定转速" if on
                             else "关闭时两个风扇使用同一目标转速")

    def _curve_changed(self):
        if self._syncing:
            return
        self.mgr.curve = self.curve.points_copy()
        self.mgr.save_config()
        if self.mgr.mode in (fcmod.MODE_CUSTOM, fcmod.MODE_ZERO):
            self.mgr.force_apply()

    def _reset_curve(self):
        self._syncing = True
        self.curve.set_points(fcmod.DEFAULT_CURVE)
        self._syncing = False
        self.mgr.curve = self.curve.points_copy()
        self.mgr.save_config()
        self.toast("已恢复参考曲线（30℃ 0% → 85℃ 100%）", "info")

    def _set_opt(self, key, v):
        if self._syncing:
            return
        setattr(self.mgr, key, v)
        if key in ("start_temp", "stop_temp") and self.mgr.stop_temp >= self.mgr.start_temp:
            # 保证停止温度低于启动温度，避免启停抖动
            if key == "stop_temp":
                self.mgr.stop_temp = max(30, self.mgr.start_temp - 2)
            else:
                self.mgr.start_temp = min(80, self.mgr.stop_temp + 2)
            self._syncing = True
            self.sl_start.set_value(self.mgr.start_temp)
            self.sl_stop.set_value(self.mgr.stop_temp)
            self._syncing = False
        self.mgr.save_config()
        if self.mgr.mode != fcmod.MODE_AUTO:
            self.mgr.force_apply()

    def _toggle_autoload(self, on):
        if self._syncing:
            return
        self.mgr.autoload = bool(on)
        self.mgr.save_config()

    def _probe_zero(self):
        if not privilege.is_admin():
            self.toast("零转速检测需要管理员权限（会真实写入 0%）", "warning")
            return
        ok, msg = self.mgr.ctl.probe_zero_rpm()
        self.mgr.zero_supported = ok
        self.mgr.zero_probe = msg
        self.mgr.save_config()
        self.lbl_zero.setText(("零转速可用：" if ok else "零转速不可用：") + msg)
        self.lbl_zero.setStyleSheet(
            f"color:{theme.OK if ok else theme.WARN}; font-size:10.5px;")
        self.toast(("硬件支持零转速" if ok else "硬件不支持零转速") + f"：{msg}",
                   "ok" if ok else "warning")
        self._sync_from_manager()

    def _save_profile(self):
        ok, msg = self.mgr.save_profile(self.edit_name.text())
        self.toast(f"方案已保存：{msg.split(chr(92))[-1]}" if ok else msg, "ok" if ok else "danger")
        self._refresh_profiles()

    def _refresh_profiles(self):
        self.combo.clear()
        names = self.mgr.list_profiles()
        self.combo.addItems(names)
        if not names:
            self.combo.addItem("（暂无方案）")

    def _load_profile(self):
        name = self.combo.currentText()
        if not name or name.startswith("（"):
            self.toast("请先保存一个方案", "warning")
            return
        ok, msg = self.mgr.load_profile(name)
        self._sync_from_manager()
        self.toast(f"已加载方案 {name}" if ok else f"加载失败：{msg}", "ok" if ok else "danger")

    def _delete_profile(self):
        name = self.combo.currentText()
        if not name or name.startswith("（"):
            return
        ok, msg = self.mgr.delete_profile(name)
        self.toast(msg, "ok" if ok else "danger")
        self._refresh_profiles()

    def _restore_factory(self):
        ok, msg = self.mgr.restore_factory()
        self._sync_from_manager()
        self.toast(msg, "ok" if ok else "danger")

    # ---------------------------------------------------------------- 同步
    def _sync_from_manager(self):
        m = self.mgr
        self._syncing = True
        for k, b in self.mode_btns.items():
            _set_btn_kind(b, "Primary" if k == m.mode else "Ghost")
            b.setChecked(k == m.mode)

        self.kv_mode.set_value(fcmod.MODE_LABELS.get(m.mode, m.mode))
        self.mode_hint.setText(MODE_HINT.get(m.mode, ""))
        self.curve.set_points(fcmod.PRESET_CURVES.get(m.mode, m.curve)
                              if m.mode in (fcmod.MODE_ULTRA, fcmod.MODE_SILENT,
                                            fcmod.MODE_PERFORMANCE) else m.curve)
        self.curve.set_editable(m.mode in (fcmod.MODE_CUSTOM, fcmod.MODE_ZERO))
        self.sl_manual.set_value(m.manual)
        self.sw_ind.setChecked(m.independent)
        self.sw_autoload.setChecked(m.autoload)
        self.sl_start.set_value(m.start_temp)
        self.sl_stop.set_value(m.stop_temp)
        self.sl_boost.set_value(m.boost_temp)
        self.sl_hyst.set_value(m.hysteresis)
        self.sl_int.set_value(int(m.interval))

        info = m.ctl.capability()
        if info["writable"]:
            self.badge.set_kind("ok", "可写入硬件")
        elif "管理员" in (info["reason"] or ""):
            self.badge.set_kind("warn", "需管理员权限")
        else:
            self.badge.set_kind("danger", "硬件不支持")
        self.kv_state.set_value(("过温保护 100%" if (m.temp or 0) >= m.protect_temp() and m.mode != "auto"
                                 else (m.last_action or ("驱动自动调速" if m.mode == "auto"
                                                         else fcmod.MODE_LABELS.get(m.mode, "")))))
        self.kv_fans.set_value(f"{info['fans']} 个（" +
                               ("/".join(str(d) for d in info['duties'] if d is not None) or '--') + "%）")
        self.kv_rpm_src.set_value("不可用：该卡不提供 RPM" if info["rpm"] is None
                                  else f"{info['rpm']} RPM")
        pol = m.ctl.policy(0)
        self.kv_policy.set_value({0: "AUTO（驱动自动）", 1: "MANUAL（软件接管）"}.get(pol, str(pol)))
        if m.zero_supported:
            self.lbl_zero.setText("零转速可用：" + (m.zero_probe or "已通过实测"))
            self.lbl_zero.setStyleSheet(f"color:{theme.OK}; font-size:10.5px;")
        elif m.zero_probe:
            self.lbl_zero.setText("零转速不可用：" + m.zero_probe)
            self.lbl_zero.setStyleSheet(f"color:{theme.WARN}; font-size:10.5px;")
        zb = self.mode_btns.get(fcmod.MODE_ZERO)
        if zb is not None:
            dead = bool(m.zero_probe) and not m.zero_supported
            zb.setEnabled(not dead)
            zb.setToolTip("实测该显卡不支持停转，零转速控制已禁用" if dead
                          else "低温停转（需硬件支持，点击前会实测 0%）")
        self._syncing = False

    def _on_manager(self, _m=None):
        try:
            self._sync_badges()
        except Exception:
            pass

    def _sync_badges(self):
        m = self.mgr
        self.kv_mode.set_value(fcmod.MODE_LABELS.get(m.mode, m.mode))
        pol = m.ctl.policy(0)
        self.kv_policy.set_value({0: "AUTO（驱动自动）", 1: "MANUAL（软件接管）"}.get(pol, str(pol)))
        if m.error:
            self.badge.set_kind("danger", "写入失败")

    # ---------------------------------------------------------------- 采样
    def on_sample(self, s):
        t = s.get("temp")
        fan = s.get("fan")
        if t is not None:
            self.lbl_temp.setText(str(t))
        if fan is not None:
            self.lbl_pct.setText(str(fan))
        rpm = s.get("fan_rpm")
        self.lbl_rpm.setText(str(rpm) if rpm is not None else "无传感器")
        self.lbl_rpm.setStyleSheet(
            f"color:{theme.TEXT_DIM if rpm is not None else theme.MUTED};"
            + ("font-size:16px;" if rpm is None else ""))

        target = self.mgr.target_for(t, s.get("gpu_util"))
        self.curve.set_operating(t, fan if fan is not None else target)
        if t is not None and target is not None:
            self.lbl_curve.setText(f"工作点：{t} °C → 目标 {target}% · 实际 {fan}%")
        elif t is not None:
            self.lbl_curve.setText(f"工作点：{t} °C · 自动模式由驱动决定转速（实际 {fan}%）")

        times = self.monitor.time_axis()
        if len(times) >= 2:
            x = [v - times[0] for v in times]
            self.chart.push("temp", x, self.monitor.series("temp"))
            self.chart.push("fan", x, self.monitor.series("fan"))

        fans = [v for v in self.monitor.series("fan") if v == v]
        temps = [v for v in self.monitor.series("temp") if v == v]
        if fans and temps:
            self.stat_line.setText(
                f"样本 {len(fans)} 个 · 平均占空比 {sum(fans) / len(fans):.0f}% · "
                f"最高温度 {max(temps):.0f} °C · 当前模式 {fcmod.MODE_LABELS.get(self.mgr.mode)}")

    def on_show(self):
        self._sync_from_manager()
