"""生成应用图标（多尺寸 ICO）：深色圆角底 + 青紫渐变 GPU 芯片标识"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from PySide6.QtCore import QPointF, QRectF, Qt        # noqa: E402
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath,  # noqa: E402
                           QPen, QPixmap)
from PySide6.QtWidgets import QApplication            # noqa: E402

app = QApplication([])

S = 512
pm = QPixmap(S, S)
pm.fill(Qt.GlobalColor.transparent)
p = QPainter(pm)
p.setRenderHint(QPainter.RenderHint.Antialiasing)

# 背景
bg = QLinearGradient(0, 0, S, S)
bg.setColorAt(0, QColor("#0C1119"))
bg.setColorAt(1, QColor("#06070B"))
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(bg)
p.drawRoundedRect(QRectF(8, 8, S - 16, S - 16), 96, 96)

# 外渐变描边
ring = QLinearGradient(0, 0, S, S)
ring.setColorAt(0, QColor("#25D0F0"))
ring.setColorAt(1, QColor("#8B5CF6"))
p.setBrush(Qt.BrushStyle.NoBrush)
p.setPen(QPen(ring, 10))
p.drawRoundedRect(QRectF(18, 18, S - 36, S - 36), 88, 88)

# 芯片外框
chip = QRectF(S * 0.27, S * 0.27, S * 0.46, S * 0.46)
p.setPen(QPen(QColor("#2A3550"), 6))
p.setBrush(QColor("#111826"))
p.drawRoundedRect(chip, 34, 34)

# 芯片引脚
p.setPen(QPen(QColor("#1F2A40"), 8))
for i in range(4):
    off = S * 0.33 + i * S * 0.075
    p.drawLine(QPointF(off, S * 0.235), QPointF(off, S * 0.27))
    p.drawLine(QPointF(off, S * 0.73), QPointF(off, S * 0.765))
    p.drawLine(QPointF(S * 0.235, off), QPointF(S * 0.27, off))
    p.drawLine(QPointF(S * 0.73, off), QPointF(S * 0.765, off))

# 内部三道斜杠（速度/性能标识）
slash = QLinearGradient(S * 0.3, S * 0.7, S * 0.7, S * 0.3)
slash.setColorAt(0, QColor("#25D0F0"))
slash.setColorAt(1, QColor("#A78BFA"))
p.setPen(QPen(slash, 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
for i in range(3):
    x = S * 0.395 + i * S * 0.075
    p.drawLine(QPointF(x, S * 0.62), QPointF(x + S * 0.09, S * 0.38))

p.end()

out_dir = os.path.join(BASE, "app")
os.makedirs(out_dir, exist_ok=True)
png_path = os.path.join(out_dir, "galax_gpu_master.png")
pm.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
          Qt.TransformationMode.SmoothTransformation).save(png_path)

from PIL import Image        # noqa: E402

img = Image.open(png_path).convert("RGBA")
ico_path = os.path.join(out_dir, "galax_gpu_master.ico")
img.save(ico_path, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("saved", png_path, ico_path)
app.quit()