"""实时监控轮询与历史数据"""
import collections
import csv
import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import logbook, nvapi, nvml_api, settings

METRIC_DEFS = [
    ("temp", "GPU 温度", "°C"),
    ("gpu_util", "GPU 使用率", "%"),
    ("vram_pct", "显存占用率", "%"),
    ("clock_core", "核心频率", "MHz"),
    ("clock_mem", "显存频率", "MHz"),
    ("power", "GPU 功耗", "W"),
    ("fan", "风扇转速", "%"),
    ("voltage", "GPU 电压", "V"),
]


class Monitor(QObject):
    sample = Signal(dict)
    failed = Signal(str)
    recovered = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nvml = nvml_api.get_nvml()
        self.nvapi = nvapi.get_nvapi()
        self.cfg = settings.get_settings()
        self.points = int(self.cfg.get("history_points", 300))
        self.history = collections.defaultdict(lambda: collections.deque(maxlen=self.points))
        self.times = collections.deque(maxlen=self.points)
        self.last = None
        self._errors = 0
        self._failed = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self.session_start = time.time()
        self.session = {"samples": 0, "temp_max": None, "power_max": None,
                        "util_sum": 0.0, "clock_max": None}

    # ---------------------------------------------------------------- 控制
    def start(self):
        self._timer.start(int(self.cfg.get("poll_ms", 1000)))

    def stop(self):
        self._timer.stop()

    def set_interval(self, ms):
        self.cfg.set("poll_ms", ms)
        self._timer.start(int(ms))

    # ---------------------------------------------------------------- 轮询
    def poll(self):
        if not self.nvml.ready:
            if not self._failed:
                self._failed = True
                self.failed.emit(self.nvml.error or "NVML 不可用")
            return
        try:
            s = self.nvml.snapshot(0)
        except Exception as e:
            s = None
            logbook.log(f"采样异常：{e}", "warning")
        if not s:
            self._errors += 1
            if self._errors >= 3 and not self._failed:
                self._failed = True
                self.failed.emit("连续 3 次读取显卡数据失败，请检查驱动状态")
            return

        if self._failed:
            self._failed = False
            self.recovered.emit()
        self._errors = 0

        # 电压来自 NVAPI（NVML 不提供）
        if self.nvapi.ok:
            if "voltage" not in s:
                v = None
                try:
                    v = self.nvapi.voltage()
                except Exception:
                    v = None
                s["voltage"] = v
        s["time"] = time.time()

        # NVML 的 memory 利用率指显存控制器带宽占用，不等于显存容量占用，
        # 这里按“已用容量 / 总容量”计算真实占用率
        if s.get("mem_total") and s.get("mem_used") is not None:
            s["vram_pct"] = round(s["mem_used"] / s["mem_total"] * 100.0, 1)

        for key, _, _ in METRIC_DEFS:
            val = s.get(key)
            self.history[key].append(val if val is not None else float("nan"))
        self.times.append(s["time"])
        self.last = s

        sess = self.session
        sess["samples"] += 1
        if s.get("temp") is not None:
            sess["temp_max"] = max(sess["temp_max"] or 0, s["temp"])
        if s.get("power") is not None:
            sess["power_max"] = max(sess["power_max"] or 0, s["power"])
        if s.get("clock_core") is not None:
            sess["clock_max"] = max(sess["clock_max"] or 0, s["clock_core"])
        if s.get("gpu_util") is not None:
            sess["util_sum"] += s["gpu_util"]

        self.sample.emit(s)

    # ---------------------------------------------------------------- 导出
    def export_csv(self, path, minutes=None):
        keys = [k for k, _, _ in METRIC_DEFS]
        n = len(self.times)
        rows = min(n, int(minutes * 60000 / max(1, self.cfg.get("poll_ms", 1000)))) if minutes else n
        start = n - rows
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["时间"] + [f"{label}({unit})" for _, label, unit in METRIC_DEFS])
            for i in range(start, n):
                ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.times[i]))
                vals = []
                for k in keys:
                    v = list(self.history[k])[i] if i < len(self.history[k]) else None
                    if v is None or v != v:
                        vals.append("")
                    else:
                        vals.append(round(v, 2) if isinstance(v, float) else v)
                w.writerow([ts] + vals)
        return rows

    def stats(self):
        """当前会话统计（真实累计值）"""
        out = {}
        for k, label, unit in METRIC_DEFS:
            vals = [v for v in self.history[k] if v == v and v is not None]
            if not vals:
                out[k] = None
                continue
            out[k] = {"min": min(vals), "max": max(vals), "avg": sum(vals) / len(vals),
                      "last": vals[-1]}
        return out

    def series(self, key):
        return list(self.history[key])

    def time_axis(self):
        return list(self.times)