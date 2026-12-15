"""APP 监控中心页面共用：格式化、表格、排行条、分类色"""
import time

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from .. import theme


# ------------------------------------------------------------------ 格式化
def fmt_pct(v, digits=1):
    return "--" if v is None else f"{v:.{digits}f}"


def fmt_mb(v, digits=0):
    if v is None:
        return "--"
    if v >= 1024:
        return f"{v / 1024:.2f} GB"
    return f"{v:.{digits}f} MB"


def fmt_rate(v):
    """磁盘 / 网络：MB/s，极小值给 KB"""
    if v is None:
        return "N/A"
    if 0 < v < 0.1:
        return f"{v * 1024:.0f} KB/s"
    return f"{v:.2f} MB/s"


def fmt_rw(a, b):
    """一行显示 读/写（下行/上行）：单位只出现一次，避免表格列被截断"""
    if a is None or b is None:
        return "N/A"
    if max(a, b) < 0.1:
        return f"{a * 1024:.0f} / {b * 1024:.0f} KB/s"
    return f"{a:.2f} / {b:.2f} MB/s"


def fmt_dur(sec):
    if sec is None:
        return "--"
    sec = int(max(0, sec))
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return f"{d}天 {h}小时"
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fmt_dur_min(sec):
    if not sec:
        return "0 秒"
    if sec < 60:
        return f"{sec:.0f} 秒"
    m = sec / 60
    if m >= 60:
        return f"{m / 60:.1f} 小时"
    return f"{m:.0f} 分钟"


def fmt_time(ts):
    try:
        return time.strftime("%m-%d %H:%M:%S", time.localtime(ts))
    except Exception:
        return "--"


def ago(ts):
    d = time.time() - (ts or 0)
    if d < 60:
        return "刚刚"
    if d < 3600:
        return f"{int(d // 60)} 分钟前"
    if d < 86400:
        return f"{int(d // 3600)} 小时前"
    return f"{int(d // 86400)} 天前"


def level_color(level):
    return {"danger": theme.DANGER, "warn": theme.WARN}.get(level, theme.ACCENT)


METRIC_NAMES = {"cpu": "CPU", "gpu": "GPU", "mem": "内存", "vram": "显存",
                "net": "网络", "hung": "无响应", "vram_free": "显存余量"}


# ------------------------------------------------------------------ 表格
def make_table(headers, widths=None, stretch_col=0, row_h=34, sortable=False):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(row_h)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.setAlternatingRowColors(False)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    t.setSortingEnabled(sortable)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    t.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    hh = t.horizontalHeader()
    hh.setHighlightSections(False)
    hh.setFixedHeight(32)
    hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    if widths:
        for i, w in enumerate(widths):
            if w is None:
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
            else:
                t.setColumnWidth(i, w)
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
    else:
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if stretch_col is not None and widths:
        hh.setSectionResizeMode(stretch_col, QHeaderView.ResizeMode.Stretch)
    return t


def cell(text, color=None, mono=True, align_right=False, bold=False):
    it = QTableWidgetItem("" if text is None else str(text))
    if color:
        it.setForeground(QColor(color))
    font = QFont("Consolas" if mono else "Microsoft YaHei UI", 9)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    it.setFont(font)
    if align_right:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    else:
        it.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return it


def update_table(table, rows, colors=None):
    """rows: list[list[str]]；尽量原地更新，避免每秒重建 400 行造成闪烁"""
    n = len(rows)
    if table.rowCount() != n:
        table.setRowCount(n)
    for r, vals in enumerate(rows):
        for c, v in enumerate(vals):
            item = table.item(r, c)
            text = "" if v is None else str(v)
            if item is None:
                table.setItem(r, c, cell(text))
            elif item.text() != text:
                item.setText(text)
        if colors:
            for c, col in colors(r).items():
                it = table.item(r, c)
                if it is not None:
                    it.setForeground(QColor(col))


# ------------------------------------------------------------------ 排行条
class BarRow(QWidget):
    """一行排行：名次 + 名称 + 条 + 数值（点击可选）"""
    clicked = Signal(str)

    def __init__(self, rank, name, value_text, frac, color=None, sub="", key="", parent=None):
        super().__init__(parent)
        self.key = key
        self._frac = max(0.0, min(1.0, frac))
        self._color = QColor(color or theme.ACCENT)
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.setLayout(lay)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.CARD_HI))
            p.drawRoundedRect(r, 8, 8)

        # 名次
        p.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(4, 0, 24, r.height()), Qt.AlignmentFlag.AlignVCenter, self._rank)
        # 名称
        p.setFont(QFont("Microsoft YaHei UI", 9))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(34, 0, 196, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._name)
        # 条
        bx, bw = 238, max(40, self.width() - 238 - 104)
        by = r.center().y() - 3
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TRACK))
        p.drawRoundedRect(QRectF(bx, by, bw, 6), 3, 3)
        if self._frac > 0.001:
            g = QColor(self._color)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(bx, by, max(3, bw * self._frac), 6), 3, 3)
        # 数值
        p.setFont(QFont("Consolas", 9, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(self.width() - 92, 0, 88, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self._text)
        p.end()

    def set_data(self, name, text, frac, color=None, sub=""):
        self._name, self._text = name, text
        self._frac = max(0.0, min(1.0, frac))
        if color:
            self._color = QColor(color)
        self.update()

    _rank = ""
    _name = ""
    _text = ""


def bar_row(rank, name, text, frac, color=None, key=""):
    w = BarRow(rank, name, text, frac, color, key=key)
    w._rank = f"{rank:02d}"
    w._name = name
    w._text = text
    return w


# ------------------------------------------------------------------ 杂项
def hint(text, color=None):
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color:{color or theme.MUTED}; font-size:11.5px;")
    return lab


def pill(text, color=None, bg=None):
    color = color or theme.ACCENT
    c = QColor(color)
    lab = QLabel(text)
    lab.setStyleSheet(
        f"color:{color}; background:rgba({c.red()},{c.green()},{c.blue()},0.12);"
        f"border:1px solid rgba({c.red()},{c.green()},{c.blue()},0.30);"
        "border-radius:9px; padding:3px 9px; font-size:11px;")
    return lab


def hline():
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background:{theme.ROW_LINE};")
    return f


class InfoGrid(QWidget):
    """两列信息表：左列固定宽度说明，右列自动换行的值（进程详情用）"""

    def __init__(self, pairs, key_width=78, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QGridLayout
        self._vals = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        grid.setColumnMinimumWidth(0, key_width)
        grid.setColumnStretch(1, 1)
        for i, (key, label) in enumerate(pairs):
            k = QLabel(label)
            k.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
            k.setFixedWidth(key_width)
            k.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            v = QLabel("--")
            v.setWordWrap(True)
            v.setStyleSheet(f"color:{theme.TEXT}; font-size:12px;")
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(k, i, 0)
            grid.addWidget(v, i, 1)
            self._vals[key] = v
        grid.setRowStretch(len(pairs), 1)

    def set(self, key, text, color=None, mono=False):
        lab = self._vals.get(key)
        if lab is None:
            return
        lab.setText(str(text))
        style = f"color:{color or theme.TEXT}; font-size:12px;"
        if mono:
            style += ' font-family:"Consolas";'
        lab.setStyleSheet(style)
