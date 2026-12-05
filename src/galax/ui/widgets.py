"""自定义控件库：卡片、指标块、仪表盘、实时曲线、开关、分段选择器等"""
import math
from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import icons, theme


# ------------------------------------------------------------------ 基础
class ValueAnim(QVariantAnimation):
    """数值动画：用回调把 0→1 的插值交给控件自己处理。

    原来是 QPropertyAnimation 去动画 Python 的 property()，PySide6 并不会真的驱动它，
    属性永远停在初值——开关看起来“点不动”、卡片没有悬停效果、侧栏选中项不亮，
    都是同一个原因。改用 QVariantAnimation + 回调后动画真实生效。
    """

    def __init__(self, apply, ms=150, parent=None):
        super().__init__(parent)
        self._apply = apply
        self._value = 0.0
        self.setDuration(ms)
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.valueChanged.connect(self._on_value)

    def _on_value(self, v):
        self._value = float(v)
        self._apply(self._value)

    def set_now(self, v):
        self.stop()
        self._value = float(v)
        self._apply(self._value)

    def to(self, target):
        self.stop()
        self.setStartValue(self._value)
        self.setEndValue(float(target))
        self.start()


class Card(QFrame):
    """圆角深色卡片，可带标题"""
    clicked = Signal()

    def __init__(self, title=None, hint=None, icon=None, accent=None, parent=None, padding=16):
        super().__init__(parent)
        self._accent = accent
        self._hover = 0.0
        self._anim = ValueAnim(self._apply_hover, 160, self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(10)
        if title:
            head = QHBoxLayout()
            head.setSpacing(8)
            if icon:
                ic = _IconLabel(icon, 16, theme.TEXT_DIM)
                head.addWidget(ic)
            t = QLabel(title)
            t.setObjectName("CardTitle")
            head.addWidget(t)
            self.title_label = t
            if hint:
                self.hint_label = QLabel(hint)
                self.hint_label.setObjectName("CardHint")
                head.addWidget(self.hint_label)
            head.addStretch(1)
            self.header = head
            self.body.addLayout(head)
        else:
            self.header = None

    # 动画属性
    def _apply_hover(self, v):
        self._hover = v
        self.update()

    def enterEvent(self, e):
        if self._accent:
            self._anim.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._anim.to(0.0)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_card_bg(p, QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                            theme.RADIUS, self._hover, self._accent)
        p.end()

    def add(self, w, stretch=0):
        if isinstance(w, QWidget):
            self.body.addWidget(w, stretch)
        else:
            self.body.addLayout(w, stretch)
        return w


class _IconLabel(QLabel):
    def __init__(self, name, size=16, color=theme.TEXT_DIM, parent=None):
        super().__init__(parent)
        self._name, self._size, self._color = name, size, color
        self.setFixedSize(size, size)
        self.setPixmap(icons.icon_pixmap(name, size, color, dpr=self.devicePixelRatioF() or 1.0))


class Icon(QLabel):
    def __init__(self, name, size=18, color=theme.TEXT_DIM, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.set_icon(name, color, size)

    def set_icon(self, name, color=None, size=None):
        if color:
            self._color = color
        size = size or self.width()
        self.setPixmap(icons.icon_pixmap(name, size, getattr(self, "_color", theme.TEXT_DIM),
                                         dpr=self.devicePixelRatioF() or 1.0))


class Badge(QLabel):
    """状态胶囊"""
    STYLES = {
        "ok": (theme.OK, "rgba(47,217,138,0.12)"),
        "warn": (theme.WARN, "rgba(255,176,32,0.13)"),
        "danger": (theme.DANGER, "rgba(255,77,98,0.13)"),
        "info": (theme.ACCENT, "rgba(37,208,240,0.12)"),
        "idle": (theme.MUTED, "rgba(110,120,137,0.13)"),
        "violet": (theme.VIOLET, "rgba(139,92,246,0.14)"),
    }

    def __init__(self, text="", kind="idle", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_kind(kind)

    def set_kind(self, kind, text=None):
        fg, bg = self.STYLES.get(kind, self.STYLES["idle"])
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border:1px solid {_alpha(fg, 60)};"
            "border-radius:9px; padding:2px 9px; font-size:11px;")
        if text is not None:
            self.setText(text)


def _alpha(hexcolor, a):
    c = QColor(hexcolor)
    c.setAlpha(a)
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"


class LiveDot(QWidget):
    """呼吸灯"""
    def __init__(self, color=theme.OK, size=8, parent=None):
        super().__init__(parent)
        self._c = QColor(color)
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(60)
        self.setFixedSize(size * 2, size * 2)

    def _tick(self):
        self._t = (self._t + 0.06) % 1.0
        self.update()

    def set_color(self, c):
        self._c = QColor(c)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        phase = (1 - math.cos(self._t * 2 * math.pi)) / 2
        halo = QColor(self._c)
        halo.setAlpha(int(28 + 55 * (1 - phase)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        r = self.width() / 2
        p.drawEllipse(QPointF(cx, cy), r * (0.75 + 0.25 * phase), r * (0.75 + 0.25 * phase))
        p.setBrush(self._c)
        p.drawEllipse(QPointF(cx, cy), r * 0.42, r * 0.42)
        p.end()


class ActionButton(QPushButton):
    """带图标的按钮"""
    def __init__(self, text, kind="Ghost", icon_name=None, parent=None):
        super().__init__(text, parent)
        self.setObjectName(kind)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(34)
        self._icon_name = icon_name
        self._icon_color = theme.HIGHLIGHT_TEXT if kind == "Primary" else theme.TEXT_DIM
        if icon_name:
            self.setIcon(icons.icon_pixmap(icon_name, 15, self._icon_color,
                                           dpr=self.devicePixelRatioF() or 1.0))
            self.setIconSize(QSize(15, 15))
        self.setStyleSheet(self.styleSheet())


class ToggleSwitch(QAbstractButton):
    """iOS 风格开关"""
    def __init__(self, checked=False, parent=None, accent=theme.ACCENT):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(42, 22)
        self._pos = 1.0 if checked else 0.0
        self._accent = QColor(accent)
        self._anim = ValueAnim(self._apply_knob, 150, self)
        self._anim.set_now(self._pos)
        self.toggled.connect(self._on_toggle)

    def _apply_knob(self, v):
        self._pos = v
        self.update()

    def _on_toggle(self, on):
        self._anim.to(1.0 if on else 0.0)

    def setChecked(self, on):                    # noqa: N802 (Qt 命名)
        super().setChecked(on)
        if hasattr(self, "_anim"):
            self._anim.set_now(1.0 if on else 0.0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        r = rect.height() / 2
        off = QColor(theme.TRACK)
        on = QColor(self._accent)
        col = _mix(off, on, self._pos)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(rect, r, r)
        # 滑块
        d = rect.height() - 6
        x = rect.left() + 3 + self._pos * (rect.width() - d - 6)
        p.setBrush(QColor(theme.HANDLE))
        p.drawEllipse(QRectF(x, rect.top() + 3, d, d))
        p.end()


def _mix(a: QColor, b: QColor, t):
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class BarMeter(QWidget):
    """细长进度条（占用率）"""
    def __init__(self, color=theme.ACCENT, height=6, parent=None):
        super().__init__(parent)
        self._v = 0.0
        self._target = 0.0
        self._color = QColor(color)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_color(self, c):
        self._color = QColor(c)

    def set_value(self, v):
        self._target = max(0.0, min(1.0, v / 100.0))

    def _tick(self):
        d = self._target - self._v
        if abs(d) > 0.001:
            self._v += d * 0.18
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TRACK))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), r, r)
        w = self.width() * self._v
        if w > 1:
            g = QLinearGradient(0, 0, max(w, 2), 0)
            g.setColorAt(0, self._color.darker(115))
            g.setColorAt(1, self._color)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(0, 0, w, self.height()), r, r)
        p.end()


class StatTile(Card):
    """首页/监控页的指标块：图标 + 标题 + 大数字 + 单位 + 副文本"""
    def __init__(self, title, unit="", icon=None, color=theme.ACCENT, parent=None, big=True):
        super().__init__(parent=parent, padding=15)
        self._color = QColor(color)
        self.body.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(7)
        if icon:
            top.addWidget(Icon(icon, 15, color))
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:11.5px;")
        top.addWidget(self.title_label)
        top.addStretch(1)
        self.badge = Badge("", "idle")
        self.badge.hide()
        top.addWidget(self.badge)
        self.body.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(4)
        row.setContentsMargins(0, 2, 0, 0)
        self.value_label = QLabel("--")
        f = QFont("Consolas", 24 if big else 19)
        f.setWeight(QFont.Weight.Bold)
        self.value_label.setFont(f)
        self.value_label.setStyleSheet(f"color:{theme.TEXT};")
        row.addWidget(self.value_label)
        self.unit_label = QLabel(unit)
        self.unit_label.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px; padding-top:8px;")
        row.addWidget(self.unit_label, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        self.body.addLayout(row)

        self.sub_label = QLabel("")
        self.sub_label.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.body.addWidget(self.sub_label)
        self.meter = None

    def set_value(self, text, sub=None, color=None):
        self.value_label.setText(str(text))
        if color:
            self.value_label.setStyleSheet(f"color:{color};")
        if sub is not None:
            self.sub_label.setText(sub)

    def add_meter(self, color=None):
        self.meter = BarMeter(color or self._color.name())
        self.body.addWidget(self.meter)
        return self.meter

    def add_spark(self, color=None, height=30):
        self.spark = Sparkline(color or self._color.name())
        self.spark.setMinimumHeight(height)
        self.spark.setMaximumHeight(height)
        self.body.addWidget(self.spark)
        return self.spark

    def set_badge(self, text, kind="ok"):
        if not text:
            self.badge.hide()
        else:
            self.badge.set_kind(kind, text)
            self.badge.show()


class Gauge(QWidget):
    """半圆/整圆仪表盘"""
    def __init__(self, minv=0, maxv=100, unit="", color=theme.ACCENT, parent=None,
                 start=210, span=240, thickness=9, caption=""):
        super().__init__(parent)
        self._min, self._max = minv, maxv
        self._v = 0.0
        self._target = 0.0
        self._unit = unit
        self._color = QColor(color)
        self._start, self._span, self._th = start, span, thickness
        self._caption = caption
        self.setMinimumSize(96, 96)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def set_value(self, v):
        self._target = max(self._min, min(self._max, v if v is not None else self._min))

    def set_color(self, c):
        self._color = QColor(c)

    def _tick(self):
        d = self._target - self._v
        if abs(d) > 0.05:
            self._v += d * 0.2
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 6
        rect = QRectF((self.width() - side) / 2 + 3, (self.height() - side) / 2 + 3, side - 6, side - 6)
        # 轨道
        pen = QPen(QColor(theme.TRACK), self._th)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, int(self._start * 16), int(-self._span * 16))
        # 进度
        frac = 0 if self._max == self._min else (self._v - self._min) / (self._max - self._min)
        frac = max(0.0, min(1.0, frac))
        if frac > 0.001:
            g = QLinearGradient(rect.topLeft(), rect.bottomRight())
            g.setColorAt(0, self._color.lighter(115))
            g.setColorAt(1, self._color.darker(120))
            pen = QPen(g, self._th)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, int(self._start * 16), int(-self._span * frac * 16))

        # 发光端点
        if frac > 0.01:
            ang = math.radians(self._start - self._span * frac)
            cx = rect.center().x() + math.cos(ang) * rect.width() / 2
            cy = rect.center().y() - math.sin(ang) * rect.height() / 2
            gl = QRadialGradient(QPointF(cx, cy), self._th * 2.2)
            c = QColor(self._color)
            c.setAlpha(150)
            gl.setColorAt(0, c)
            c2 = QColor(self._color)
            c2.setAlpha(0)
            gl.setColorAt(1, c2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(gl)
            p.drawEllipse(QPointF(cx, cy), self._th * 2.2, self._th * 2.2)

        # 数值
        txt = "--" if self._target is None else f"{self._v:.0f}"
        f = QFont("Consolas", max(15, int(side / 5.2)))
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        r2 = QRectF(rect.left(), rect.top() + side * 0.16, rect.width(), side * 0.36)
        p.drawText(r2, Qt.AlignmentFlag.AlignCenter, txt)
        p.setFont(QFont("Microsoft YaHei UI", max(8, int(side / 15))))
        p.setPen(QColor(theme.MUTED))
        r3 = QRectF(rect.left(), rect.top() + side * 0.42, rect.width(), side * 0.2)
        p.drawText(r3, Qt.AlignmentFlag.AlignCenter, self._unit or self._caption)
        p.end()


class Sparkline(QWidget):
    """迷你趋势线（自定义绘制，轻量）"""
    def __init__(self, color=theme.ACCENT, max_points=60, parent=None, fill=True):
        super().__init__(parent)
        self._data = []
        self._max_points = max_points
        self._color = QColor(color)
        self._fill = fill
        self.setMinimumHeight(34)

    def set_color(self, c):
        self._color = QColor(c)

    def push(self, v):
        if v is None:
            return
        self._data.append(float(v))
        if len(self._data) > self._max_points:
            self._data = self._data[-self._max_points:]
        self.update()

    def set_data(self, arr):
        self._data = [float(x) for x in arr][-self._max_points:]
        self.update()

    def paintEvent(self, e):
        if len(self._data) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        lo, hi = min(self._data), max(self._data)
        if hi - lo < 1e-6:
            hi = lo + 1
        pad = 3
        pts = []
        n = len(self._data)
        for i, v in enumerate(self._data):
            x = pad + (w - pad * 2) * (i / max(1, n - 1))
            y = h - pad - (h - pad * 2) * ((v - lo) / (hi - lo))
            pts.append(QPointF(x, y))
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        if self._fill:
            fill = QPainterPath(path)
            fill.lineTo(QPointF(pts[-1].x(), h))
            fill.lineTo(QPointF(pts[0].x(), h))
            fill.closeSubpath()
            g = QLinearGradient(0, 0, 0, h)
            c = QColor(self._color)
            c.setAlpha(70)
            g.setColorAt(0, c)
            c2 = QColor(self._color)
            c2.setAlpha(0)
            g.setColorAt(1, c2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawPath(fill)
        pen = QPen(self._color, 1.6)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class SegmentedControl(QWidget):
    """分段选择器（性能/均衡/静音）"""
    changed = Signal(str)

    def __init__(self, items, current=None, parent=None):
        super().__init__(parent)
        self._items = list(items)
        self._current = current or self._items[0]
        self.setFixedHeight(32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = -1
        self.setMouseTracking(True)

    def current(self):
        return self._current

    def set_current(self, key):
        if key in self._items:
            self._current = key
            self.update()

    def _rect_for(self, i):
        w = self.width() / len(self._items)
        return QRectF(i * w + 2, 2, w - 4, self.height() - 4)

    def mouseMoveEvent(self, e):
        idx = -1
        for i in range(len(self._items)):
            if self._rect_for(i).contains(e.position()):
                idx = i
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        for i in range(len(self._items)):
            if self._rect_for(i).contains(e.position()):
                if self._items[i] != self._current:
                    self._current = self._items[i]
                    self.update()
                    self.changed.emit(self._current)
                return

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(QColor(theme.BG_SOFT))
        p.drawRoundedRect(r, 9, 9)
        for i, key in enumerate(self._items):
            rect = self._rect_for(i)
            active = key == self._current
            if active:
                g = QLinearGradient(rect.topLeft(), rect.bottomRight())
                c1 = QColor(theme.ACCENT_DEEP)
                c1.setAlpha(190)
                c2 = QColor(theme.VIOLET_SOFT)
                c2.setAlpha(190)
                g.setColorAt(0, c1)
                g.setColorAt(1, c2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(rect, 7, 7)
            elif i == self._hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.CARD_HI))
                p.drawRoundedRect(rect, 7, 7)
            p.setFont(QFont("Microsoft YaHei UI", 10,
                            QFont.Weight.DemiBold if active else QFont.Weight.Normal))
            p.setPen(QColor(theme.NAV_ACTIVE_TEXT) if active else QColor(theme.TEXT_DIM))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, key)
        p.end()


class ValueSlider(QWidget):
    """带数值输入的滑条"""
    valueChanged = Signal(int)

    def __init__(self, minv, maxv, value, unit="", step=1, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout, QSlider, QSpinBox
        self._min, self._max, self._step = minv, maxv, step
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minv, maxv)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(step * 10)
        self.slider.setValue(value)
        self.spin = QSpinBox()
        self.spin.setRange(minv, maxv)
        self.spin.setSingleStep(step)
        self.spin.setValue(value)
        self.spin.setSuffix(unit)
        self.spin.setFixedWidth(104)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def _from_slider(self, v):
        if self.spin.value() != v:
            self.spin.blockSignals(True)
            self.spin.setValue(v)
            self.spin.blockSignals(False)
        self.valueChanged.emit(v)

    def _from_spin(self, v):
        if self.slider.value() != v:
            self.slider.blockSignals(True)
            self.slider.setValue(v)
            self.slider.blockSignals(False)
        self.valueChanged.emit(v)

    def value(self):
        return self.slider.value()

    def set_value(self, v):
        self.slider.setValue(int(v))

    def setEnabled(self, on):
        super().setEnabled(on)
        self.slider.setEnabled(on)
        self.spin.setEnabled(on)


class SectionTitle(QWidget):
    def __init__(self, title, sub="", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        if sub:
            s = QLabel(sub)
            s.setObjectName("PageSub")
            s.setWordWrap(True)
            lay.addWidget(s)


class KeyValueRow(QWidget):
    """键值行：左侧灰字，右侧白字"""
    def __init__(self, key, value="--", mono=False, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 5, 0, 5)
        lay.setSpacing(8)
        self.k = QLabel(key)
        self.k.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        self.v = QLabel(str(value))
        style = f"color:{theme.TEXT}; font-size:12.5px;"
        if mono:
            style += ' font-family:"Consolas";'
        self.v.setStyleSheet(style)
        self.v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.k)
        lay.addStretch(1)
        lay.addWidget(self.v)

    def set_value(self, v, color=None):
        self.v.setText(str(v))
        if color:
            self.v.setStyleSheet(f"color:{color}; font-size:12.5px;")


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background:{theme.ROW_LINE};")


class Toast(QWidget):
    """右下角浮层提示"""
    def __init__(self, parent, text, kind="info", ms=2600):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(14, 10, 16, 10)
        self._lay.setSpacing(9)
        color = {"info": theme.ACCENT, "ok": theme.OK, "warn": theme.WARN,
                 "danger": theme.DANGER}.get(kind, theme.ACCENT)
        ic = Icon({"info": "bell", "ok": "check", "warn": "warn", "danger": "warn"}.get(kind, "bell"),
                  16, color)
        self._lay.addWidget(ic)
        lab = QLabel(text)
        lab.setStyleSheet(f"color:{theme.TEXT}; font-size:12.5px; background:transparent;")
        lab.setWordWrap(True)
        self._lay.addWidget(lab)
        self.setStyleSheet(
            f"background:{theme.CARD_HI}; border:1px solid {_alpha(color, 90)};"
            "border-radius:10px;")
        self.adjustSize()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.close)
        self._timer.start(ms)
        self.show()
        self.raise_()


class LineChart(QWidget):
    """基于 pyqtgraph 的实时曲线"""
    def __init__(self, series, y_range=None, unit="", parent=None, show_legend=True,
                 fill_first=False):
        super().__init__(parent)
        import pyqtgraph as pg
        self.pg = pg
        self.setMinimumHeight(180)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.plot = pg.PlotWidget(background=None)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.plot.setMenuEnabled(False)
        self.plot.showGrid(x=False, y=True, alpha=0.10)
        pi = self.plot.getPlotItem()
        pi.setContentsMargins(0, 4, 6, 0)
        for ax in ("left", "bottom"):
            axis = pi.getAxis(ax)
            axis.setPen(pg.mkPen(color=theme.ROW_LINE, width=1))
            axis.setTextPen(pg.mkPen(color=theme.MUTED))
            axis.setStyle(tickFont=QFont("Consolas", 8))
        pi.hideAxis("bottom")
        if y_range:
            self.plot.setYRange(*y_range, padding=0.05)
        self.curves = {}
        self.legend_items = []
        colors = [theme.ACCENT, theme.VIOLET, theme.OK, theme.WARN, theme.DANGER, "#38BDF8"]
        for i, (key, label) in enumerate(series):
            c = colors[i % len(colors)]
            kw = {}
            if fill_first and i == 0:
                cc = QColor(c)
                kw = {"fillLevel": (y_range[0] if y_range else 0),
                      "fillBrush": pg.mkBrush(cc.red(), cc.green(), cc.blue(), 32)}
            curve = self.plot.plot(pen=pg.mkPen(c, width=1.7), **kw)
            curve.setDownsampling(auto=True, method="peak")
            curve.setClipToView(True)
            self.curves[key] = (curve, c, label)
        lay.addWidget(self.plot)
        if show_legend:
            leg = QHBoxLayout()
            leg.setContentsMargins(0, 0, 0, 0)
            leg.setSpacing(16)
            self._labels = {}
            for key, (curve, c, label) in self.curves.items():
                dot = QLabel("●")
                dot.setStyleSheet(f"color:{c}; font-size:9px;")
                name = QLabel(label)
                name.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
                val = QLabel("--")
                val.setStyleSheet(f"color:{theme.TEXT}; font-size:11px; font-family:Consolas;")
                row = QHBoxLayout()
                row.setSpacing(4)
                row.addWidget(dot)
                row.addWidget(name)
                row.addWidget(val)
                leg.addLayout(row)
                self._labels[key] = val
            leg.addStretch(1)
            self.legend_layout = leg

    def push(self, key, x, y):
        curve, _, _ = self.curves[key]
        curve.setData(x, y)
        if hasattr(self, "_labels") and key in self._labels:
            v = y[-1] if len(y) else None
            self._labels[key].setText("--" if v is None else f"{v:.0f}")

    def clear(self):
        for curve, _, _ in self.curves.values():
            curve.clear()


class NoDataOverlay(QWidget):
    """不可用状态遮罩：明确说明原因，绝不显示假数据"""
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self._text = text
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_text(self, t):
        self._text = t
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(8, 10, 16, 200))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(self.rect()), theme.RADIUS, theme.RADIUS)
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont("Microsoft YaHei UI", 10))
        p.drawText(self.rect().adjusted(16, 0, -16, 0),
                   Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._text)
        p.end()
