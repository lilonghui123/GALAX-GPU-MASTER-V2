"""后台线程：把联网 / 耗时操作移出 UI 线程"""
from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int, int)      # 百分比, 已完成字节, 总字节

    def __init__(self, fn, *args, wants_progress=False, parent=None, **kwargs):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._wants_progress = wants_progress

    def run(self):
        try:
            if self._wants_progress:
                self._kwargs["progress"] = self._emit
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as e:      # 真实异常原样上报给界面
            self.failed.emit(str(e))

    def _emit(self, pct, done, total):
        self.progress.emit(int(pct), int(done), int(total))