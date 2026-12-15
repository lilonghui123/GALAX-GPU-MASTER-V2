"""页面基类：滚动容器 + 通用标题条"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import theme, widgets


class BasePage(QWidget):
    SUBTITLE = ""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.identity = win.identity
        self.monitor = win.monitor
        self.cfg = win.cfg
        self._built = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(self.scroll)

        self.host = QWidget()
        self.host.setStyleSheet("background:transparent;")
        self.layout_ = QVBoxLayout(self.host)
        self.layout_.setContentsMargins(24, 18, 24, 22)
        self.layout_.setSpacing(14)
        self.scroll.setWidget(self.host)

        self.build()
        self._built = True
        # 末尾放一个弹性占位：内容不足一屏时，剩余空间归它，
        # 而不是被平均摊给 QLabel / 徽章等 Preferred 控件（会拉成竖条）。
        for i in range(self.layout_.count()):
            st = self.layout_.stretch(i)
            if st:
                self.layout_.setStretch(i, st * 10)
        self.layout_.addStretch(1)

    def build(self):
        raise NotImplementedError

    # -------------------------------------------------------------- 工具
    def row(self, *widgets, spacing=14, stretch=None):
        lay = QHBoxLayout()
        lay.setSpacing(spacing)
        for i, w in enumerate(widgets):
            if isinstance(w, QWidget):
                lay.addWidget(w, (stretch[i] if stretch else 0))
            else:
                lay.addLayout(w, (stretch[i] if stretch else 0))
        return lay

    def title_block(self, title, sub=None, actions=None):
        """页面内标题（带右侧操作区）"""
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 2)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("CardTitle")
        t.setStyleSheet("font-size:14px; font-weight:700;")
        col.addWidget(t)
        if sub:
            s = QLabel(sub)
            s.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            s.setWordWrap(True)
            col.addWidget(s)
        lay.addLayout(col, 1)
        lay.addStretch(1)
        if actions:
            for a in actions if isinstance(actions, (list, tuple)) else [actions]:
                lay.addWidget(a)
        return lay

    def add(self, w, stretch=0):
        if isinstance(w, QWidget):
            self.layout_.addWidget(w, stretch)
        else:
            self.layout_.addLayout(w, stretch)
        return w

    def toast(self, text, kind="info", ms=2600):
        self.win.toast(text, kind, ms)

    # 子类可覆盖
    def on_sample(self, s):
        pass

    def on_show(self):
        pass