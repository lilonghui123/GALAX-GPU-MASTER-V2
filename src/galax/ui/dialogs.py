"""通用对话框：文本查看、进度显示、确认"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout)

from . import theme, widgets


class _BaseDialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet(f"""
            QDialog {{ background:{theme.BG_SOFT}; }}
            QLabel {{ color:{theme.TEXT_DIM}; }}
            QPlainTextEdit {{ background:#080A10; color:{theme.TEXT_DIM};
                              border:1px solid {theme.BORDER}; border-radius:10px;
                              padding:10px; font-family:Consolas; font-size:12px; }}
            QProgressBar {{ background:#121722; border:none; border-radius:5px;
                            height:10px; text-align:center; color:{theme.TEXT_DIM}; }}
            QProgressBar::chunk {{ background:{theme.ACCENT}; border-radius:5px; }}
        """)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(20, 18, 20, 16)
        self.root.setSpacing(12)
        self.title_label = QLabel(title)
        f = QFont("Microsoft YaHei UI", 12)
        f.setBold(True)
        self.title_label.setFont(f)
        self.title_label.setStyleSheet(f"color:{theme.TEXT};")
        self.root.addWidget(self.title_label)
        theme.apply_dark_titlebar(self)


class TextViewerDialog(_BaseDialog):
    """只读文本查看（日志、诊断结果、安装日志）"""

    def __init__(self, parent, title, text, subtitle="", width=820, height=560):
        super().__init__(parent, title)
        self.resize(width, height)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setWordWrap(True)
            sub.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
            self.root.addWidget(sub)

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlainText(text)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.root.addWidget(self.text, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        b_copy = widgets.ActionButton("复制全部", "Ghost", "save")
        b_copy.clicked.connect(self._copy)
        row.addWidget(b_copy)
        b_save = widgets.ActionButton("另存为…", "Ghost", "disk")
        b_save.clicked.connect(self._save)
        row.addWidget(b_save)
        row.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.setObjectName("Primary")
        b_close.setMinimumHeight(34)
        b_close.setMinimumWidth(96)
        b_close.clicked.connect(self.accept)
        row.addWidget(b_close)
        self.root.addLayout(row)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.text.toPlainText())

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "另存为", os.path.expanduser("~/galax_log.txt"),
                                             "文本文件 (*.txt);;所有文件 (*.*)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.text.toPlainText())
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))


class ProgressDialog(_BaseDialog):
    """长任务进度（下载等）"""

    def __init__(self, parent, title, message=""):
        super().__init__(parent, title)
        self.setFixedWidth(520)
        self.cancelled = False
        self.msg = QLabel(message or "正在处理…")
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
        self.root.addWidget(self.msg)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        self.root.addWidget(self.bar)

        self.detail = QLabel("")
        self.detail.setStyleSheet(f"color:{theme.MUTED}; font-size:11px; font-family:Consolas;")
        self.root.addWidget(self.detail)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = widgets.ActionButton("取消", "Ghost", "close")
        self.btn.clicked.connect(self._cancel)
        row.addWidget(self.btn)
        self.root.addLayout(row)

    def set_progress(self, pct, done=None, total=None, text=None):
        self.bar.setValue(max(0, min(100, int(pct))))
        if done is not None and total:
            self.detail.setText(f"{done / 1048576:.1f} MB / {total / 1048576:.1f} MB"
                                f"（{pct}%）")
        if text:
            self.msg.setText(text)

    def set_text(self, text):
        self.msg.setText(text)

    def _cancel(self):
        self.cancelled = True
        self.btn.setEnabled(False)
        self.msg.setText("正在取消，请稍候…")