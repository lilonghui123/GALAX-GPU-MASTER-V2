"""轻量矢量图标（QPainter 绘制，无外部资源依赖）"""
import math
from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

_cache = {}


def _pen(color, w):
    p = QPen(QColor(color))
    p.setWidthF(w)
    p.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return p


def _draw(name, p: QPainter, color, w=1.7):
    """在 24x24 坐标系内绘制"""
    pen = _pen(color, w)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "home":
        path = QPainterPath(QPointF(3.5, 10.2))
        path.lineTo(12, 3.6)
        path.lineTo(20.5, 10.2)
        p.drawPath(path)
        p.drawRoundedRect(QRectF(5.6, 10.0, 12.8, 10.2), 2.4, 2.4)
        p.drawLine(QPointF(10.2, 20.2), QPointF(10.2, 14.4))
        p.drawLine(QPointF(13.8, 20.2), QPointF(13.8, 14.4))

    elif name == "chip":
        p.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 2.6, 2.6)
        p.drawRoundedRect(QRectF(10.0, 10.0, 4, 4), 1.0, 1.0)
        for i in (9.2, 12.0, 14.8):
            p.drawLine(QPointF(i, 3.4), QPointF(i, 6.3))
            p.drawLine(QPointF(i, 17.7), QPointF(i, 20.6))
            p.drawLine(QPointF(3.4, i), QPointF(6.3, i))
            p.drawLine(QPointF(17.7, i), QPointF(20.6, i))

    elif name == "chart":
        p.drawLine(QPointF(4, 4), QPointF(4, 20))
        p.drawLine(QPointF(4, 20), QPointF(20.4, 20))
        path = QPainterPath(QPointF(6.6, 16.4))
        path.lineTo(10.4, 11.2)
        path.lineTo(13.8, 14.0)
        path.lineTo(19.2, 6.8)
        p.drawPath(path)
        p.drawEllipse(QPointF(19.2, 6.8), 1.1, 1.1)

    elif name == "download":
        p.drawLine(QPointF(12, 3.6), QPointF(12, 14.4))
        path = QPainterPath(QPointF(8.2, 10.8))
        path.lineTo(12, 14.6)
        path.lineTo(15.8, 10.8)
        p.drawPath(path)
        p.drawLine(QPointF(4.6, 16.6), QPointF(4.6, 19.0))
        p.drawLine(QPointF(4.6, 19.0), QPointF(19.4, 19.0))
        p.drawLine(QPointF(19.4, 19.0), QPointF(19.4, 16.6))

    elif name == "gauge":
        p.drawArc(QRectF(3.6, 5.0, 16.8, 16.8), 30 * 16, 120 * 16)
        p.drawArc(QRectF(3.6, 5.0, 16.8, 16.8), 185 * 16, 145 * 16)
        p.drawLine(QPointF(12, 13.4), QPointF(16.2, 8.6))
        p.drawEllipse(QPointF(12, 13.4), 1.5, 1.5)

    elif name == "fan":
        p.drawEllipse(QPointF(12, 12), 2.1, 2.1)
        for k in range(4):
            a = math.radians(45 + k * 90)
            cx = 12 + math.cos(a) * 5.0
            cy = 12 + math.sin(a) * 5.0
            p.drawEllipse(QPointF(cx, cy), 3.1, 3.1)

    elif name == "cloud":
        path = QPainterPath()
        path.moveTo(6.5, 16.8)
        path.cubicTo(4.2, 16.8, 3.2, 14.9, 3.9, 13.1)
        path.cubicTo(4.4, 11.7, 5.8, 10.8, 7.3, 11.0)
        path.cubicTo(8.0, 8.9, 10.2, 7.8, 12.3, 8.6)
        path.cubicTo(14.0, 7.6, 16.4, 8.6, 17.0, 10.6)
        path.cubicTo(18.7, 10.9, 19.6, 12.5, 19.0, 14.0)
        path.cubicTo(18.4, 15.7, 16.9, 16.8, 14.8, 16.8)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "gamepad":
        path = QPainterPath()
        path.moveTo(7.0, 8.0)
        path.lineTo(17.0, 8.0)
        path.cubicTo(21.5, 8.0, 21.0, 16.5, 18.4, 16.5)
        path.cubicTo(16.6, 16.5, 16.0, 14.6, 12.0, 14.6)
        path.cubicTo(8.0, 14.6, 7.4, 16.5, 5.6, 16.5)
        path.cubicTo(3.0, 16.5, 2.5, 8.0, 7.0, 8.0)
        p.drawPath(path)
        p.drawLine(QPointF(7.6, 11.3), QPointF(7.6, 13.3))
        p.drawLine(QPointF(6.6, 12.3), QPointF(8.6, 12.3))
        p.drawEllipse(QPointF(16.2, 11.4), 0.75, 0.75)
        p.drawEllipse(QPointF(17.6, 13.0), 0.75, 0.75)

    elif name == "tools":
        path = QPainterPath(QPointF(14.4, 4.2))
        path.cubicTo(17.6, 3.2, 20.4, 5.0, 20.4, 8.0)
        path.lineTo(16.4, 9.6)
        path.lineTo(14.4, 4.2)
        p.drawPath(path)
        p.drawLine(QPointF(15.4, 9.4), QPointF(6.0, 18.8))
        p.drawRoundedRect(QRectF(3.6, 17.6, 3.4, 3.4), 1.0, 1.0)

    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.0, 3.0)
        for k in range(8):
            a = math.radians(k * 45)
            x1, y1 = 12 + math.cos(a) * 5.0, 12 + math.sin(a) * 5.0
            x2, y2 = 12 + math.cos(a) * 7.2, 12 + math.sin(a) * 7.2
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        p.drawEllipse(QPointF(12, 12), 6.6, 6.6)

    elif name == "power":
        p.drawArc(QRectF(4.0, 4.6, 16.0, 16.0), 60 * 16, 240 * 16)
        p.drawLine(QPointF(12, 3.4), QPointF(12, 10.6))

    elif name == "rgb":
        # 灯泡：圆顶 + 灯丝 + 螺纹
        p.drawArc(QRectF(5.6, 3.2, 12.8, 12.8), 30 * 16, 300 * 16)
        p.drawLine(QPointF(8.2, 13.4), QPointF(15.8, 13.4))
        p.drawLine(QPointF(8.8, 15.6), QPointF(15.2, 15.6))
        p.drawLine(QPointF(10.0, 17.8), QPointF(14.0, 17.8))
        p.drawLine(QPointF(10.4, 10.4), QPointF(12.0, 12.4))
        p.drawLine(QPointF(12.0, 12.4), QPointF(13.6, 10.4))

    elif name == "refresh":
        p.drawArc(QRectF(4.4, 4.4, 15.2, 15.2), 40 * 16, 280 * 16)
        path = QPainterPath(QPointF(16.6, 3.4))
        path.lineTo(19.8, 6.2)
        path.lineTo(16.2, 8.0)
        p.drawPath(path)

    elif name == "play":
        path = QPainterPath(QPointF(8.4, 5.6))
        path.lineTo(18.4, 12.0)
        path.lineTo(8.4, 18.4)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "folder":
        path = QPainterPath(QPointF(3.6, 7.4))
        path.lineTo(9.4, 7.4)
        path.lineTo(11.2, 9.4)
        path.lineTo(20.4, 9.4)
        path.lineTo(20.4, 18.6)
        path.lineTo(3.6, 18.6)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "shield":
        path = QPainterPath(QPointF(12, 3.4))
        path.lineTo(19.6, 6.2)
        path.lineTo(19.6, 12.0)
        path.cubicTo(19.6, 16.4, 16.2, 19.4, 12, 20.8)
        path.cubicTo(7.8, 19.4, 4.4, 16.4, 4.4, 12.0)
        path.lineTo(4.4, 6.2)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8.6, 12.0), QPointF(11.2, 14.6))
        p.drawLine(QPointF(11.2, 14.6), QPointF(15.6, 9.4))

    elif name == "bell":
        path = QPainterPath(QPointF(6.0, 16.4))
        path.cubicTo(7.4, 15.0, 7.4, 13.4, 7.4, 11.0)
        path.cubicTo(7.4, 7.6, 9.4, 5.6, 12, 5.6)
        path.cubicTo(14.6, 5.6, 16.6, 7.6, 16.6, 11.0)
        path.cubicTo(16.6, 13.4, 16.6, 15.0, 18.0, 16.4)
        path.lineTo(6.0, 16.4)
        p.drawPath(path)
        p.drawLine(QPointF(10.2, 19.4), QPointF(13.8, 19.4))

    elif name == "cpu":
        p.drawRoundedRect(QRectF(7.0, 7.0, 10.0, 10.0), 2.0, 2.0)
        p.drawRoundedRect(QRectF(10.6, 10.6, 2.8, 2.8), 0.8, 0.8)
        for i in (10.0, 13.4):
            p.drawLine(QPointF(4.6, i), QPointF(7.0, i))
            p.drawLine(QPointF(17.0, i), QPointF(19.4, i))

    elif name == "disk":
        p.drawEllipse(QPointF(12, 6.6), 7.4, 2.6)
        p.drawLine(QPointF(4.6, 6.6), QPointF(4.6, 17.4))
        p.drawLine(QPointF(19.4, 6.6), QPointF(19.4, 17.4))
        p.drawArc(QRectF(4.6, 14.8, 14.8, 5.2), 180 * 16, 180 * 16)

    elif name == "warn":
        path = QPainterPath(QPointF(12, 4.0))
        path.lineTo(21.0, 19.6)
        path.lineTo(3.0, 19.6)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(12, 9.6), QPointF(12, 14.4))
        p.drawPoint(QPointF(12, 16.9))

    elif name == "trash":
        p.drawLine(QPointF(4.6, 7.0), QPointF(19.4, 7.0))
        p.drawLine(QPointF(9.4, 7.0), QPointF(9.8, 4.6))
        p.drawLine(QPointF(9.8, 4.6), QPointF(14.2, 4.6))
        p.drawLine(QPointF(14.2, 4.6), QPointF(14.6, 7.0))
        p.drawRoundedRect(QRectF(6.2, 7.0, 11.6, 12.6), 2.2, 2.2)
        p.drawLine(QPointF(10.2, 10.4), QPointF(10.2, 16.4))
        p.drawLine(QPointF(13.8, 10.4), QPointF(13.8, 16.4))

    elif name == "check":
        p.drawLine(QPointF(5.0, 12.6), QPointF(9.8, 17.2))
        p.drawLine(QPointF(9.8, 17.2), QPointF(19.0, 7.0))

    elif name == "close":
        p.drawLine(QPointF(6.6, 6.6), QPointF(17.4, 17.4))
        p.drawLine(QPointF(17.4, 6.6), QPointF(6.6, 17.4))

    elif name == "plus":
        p.drawLine(QPointF(12, 5.4), QPointF(12, 18.6))
        p.drawLine(QPointF(5.4, 12), QPointF(18.6, 12))

    elif name == "save":
        p.drawRoundedRect(QRectF(4.6, 4.6, 14.8, 14.8), 2.4, 2.4)
        p.drawRoundedRect(QRectF(8.4, 4.6, 7.2, 5.2), 1.0, 1.0)
        p.drawRoundedRect(QRectF(7.6, 13.0, 8.8, 6.4), 1.0, 1.0)

    elif name == "logo":
        # 影驰风格的三斜杠标记
        for i, dx in enumerate((0, 5.2, 10.4)):
            path = QPainterPath(QPointF(3.4 + dx, 20.0))
            path.lineTo(8.6 + dx, 4.0)
            path.lineTo(11.6 + dx, 4.0)
            path.lineTo(6.4 + dx, 20.0)
            path.closeSubpath()
            p.setBrush(QColor(color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(path)
        p.setBrush(Qt.BrushStyle.NoBrush)

    elif name == "chevron":
        p.drawLine(QPointF(9.0, 5.6), QPointF(15.0, 12.0))
        p.drawLine(QPointF(15.0, 12.0), QPointF(9.0, 18.4))

    elif name == "apps":
        for x, y in ((4.2, 4.2), (13.4, 4.2), (4.2, 13.4), (13.4, 13.4)):
            p.drawRoundedRect(QRectF(x, y, 6.4, 6.4), 1.8, 1.8)

    elif name == "trophy":
        path = QPainterPath(QPointF(7.4, 4.2))
        path.lineTo(16.6, 4.2)
        path.lineTo(16.0, 10.6)
        path.cubicTo(15.6, 13.6, 13.9, 15.2, 12.0, 15.2)
        path.cubicTo(10.1, 15.2, 8.4, 13.6, 8.0, 10.6)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(3.4, 5.2, 4.6, 5.4), 90 * 16, 180 * 16)
        p.drawArc(QRectF(16.0, 5.2, 4.6, 5.4), 270 * 16, 180 * 16)
        p.drawLine(QPointF(12.0, 15.4), QPointF(12.0, 18.4))
        p.drawLine(QPointF(8.6, 19.8), QPointF(15.4, 19.8))
        p.drawLine(QPointF(9.8, 18.4), QPointF(14.2, 18.4))

    elif name == "layers":
        p.drawPolygon([QPointF(12, 3.6), QPointF(20.4, 8.4), QPointF(12, 13.2),
                       QPointF(3.6, 8.4)])
        p.drawPolyline([QPointF(3.6, 12.4), QPointF(12, 17.2), QPointF(20.4, 12.4)])
        p.drawPolyline([QPointF(3.6, 16.0), QPointF(12, 20.6), QPointF(20.4, 16.0)])

    elif name == "pie":
        p.drawEllipse(QPointF(12, 12), 8.2, 8.2)
        p.drawLine(QPointF(12, 12), QPointF(12, 3.8))
        p.drawLine(QPointF(12, 12), QPointF(19.2, 15.4))

    elif name == "list":
        for y in (6.4, 12.0, 17.6):
            p.drawPoint(QPointF(5.0, y))
            p.drawLine(QPointF(8.4, y), QPointF(19.6, y))

    elif name == "sliders":
        for y, x in ((6.6, 15.4), (12.0, 9.0), (17.4, 17.0)):
            p.drawLine(QPointF(3.6, y), QPointF(20.4, y))
            p.drawEllipse(QPointF(x, y), 2.0, 2.0)

    elif name == "activity":
        path = QPainterPath(QPointF(3.4, 13.4))
        path.lineTo(7.4, 13.4)
        path.lineTo(9.8, 6.4)
        path.lineTo(13.2, 18.2)
        path.lineTo(15.6, 11.4)
        path.lineTo(20.6, 11.4)
        p.drawPath(path)

    elif name == "search":
        p.drawEllipse(QPointF(10.6, 10.4), 6.2, 6.2)
        p.drawLine(QPointF(15.2, 15.0), QPointF(20.0, 19.8))

    elif name == "star":
        path = QPainterPath()
        for i in range(10):
            a = math.radians(-90 + i * 36)
            r = 8.4 if i % 2 == 0 else 3.8
            pt = QPointF(12 + math.cos(a) * r, 12 + math.sin(a) * r)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "bolt":
        path = QPainterPath(QPointF(13.4, 3.4))
        path.lineTo(6.2, 13.2)
        path.lineTo(11.4, 13.2)
        path.lineTo(10.4, 20.6)
        path.lineTo(17.8, 10.6)
        path.lineTo(12.4, 10.6)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.2, 8.2)
        p.drawLine(QPointF(12, 7.4), QPointF(12, 12.2))
        p.drawLine(QPointF(12, 12.2), QPointF(15.6, 14.2))

    elif name == "stop":
        p.drawRoundedRect(QRectF(7.0, 7.0, 10.0, 10.0), 2.0, 2.0)


def icon_pixmap(name, size=20, color="#A6B0C4", width_scale=1.0, dpr=1.0):
    key = (name, size, color, width_scale, dpr)
    if key in _cache:
        return _cache[key]
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 24.0
    p.scale(s, s)
    _draw(name, p, color, 1.7 * width_scale)
    p.end()
    _cache[key] = pm
    return pm


def draw_icon(p: QPainter, name, rect: QRectF, color="#A6B0C4", width_scale=1.0):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.left(), rect.top())
    s = min(rect.width(), rect.height()) / 24.0
    p.scale(s, s)
    _draw(name, p, color, 1.7 * width_scale)
    p.restore()