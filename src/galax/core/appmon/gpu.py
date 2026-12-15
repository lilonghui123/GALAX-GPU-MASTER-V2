"""按进程 GPU 使用率与显存占用（Windows 性能计数器，真实值）

GPU Engine 实例名形如：
    pid_127584_luid_0x00000000_0x00017C51_phys_0_eng_1_engtype_VideoDecode
GPU Process Memory 实例名形如：
    pid_127584_luid_0x00000000_0x00017C51_phys_0
"""
import re

from . import pdh

_ENGINE_RE = re.compile(
    r"^pid_(\d+)_luid_0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+_phys_(\d+)_eng_(\d+)_engtype_(\w+)")
_MEM_RE = re.compile(
    r"^pid_(\d+)_luid_0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+_phys_(\d+)$")

ENGINE_LABELS = {
    "3D": "3D 渲染",
    "Copy": "复制引擎",
    "VideoDecode": "视频解码",
    "VideoEncode": "视频编码",
    "VideoProcessing": "视频处理",
    "Compute": "计算",
    "Compute_0": "计算",
    "LegacyOverlay": "覆盖层",
    "Security": "安全处理",
    "Other": "其他引擎",
}


class GpuSampler:
    def __init__(self):
        self.query = pdh.Query()
        self.c_engine = self.query.add(r"\GPU Engine(*)\Utilization Percentage")
        self.c_mem = self.query.add(r"\GPU Process Memory(*)\Dedicated Usage")
        self.collects = 0
        self.error = ""
        if not self.query.ok or not (self.c_engine.ok and self.c_mem.ok):
            self.error = "GPU 性能计数器不可用（可能缺少显卡驱动性能接口）"

    @property
    def ok(self):
        return self.query.ok and self.c_engine.ok and self.c_mem.ok

    def collect(self):
        if not self.ok:
            return False
        good = self.query.collect()
        self.collects += 1
        return good

    def snapshot(self):
        """返回 {pid: {"gpu": %, "engines": {label: %}, "vram": MB}}"""
        out = {}
        if not self.ok:
            return out
        engines = self.c_engine.values()
        mem = self.c_mem.values()
        for name, value in engines.items():
            m = _ENGINE_RE.match(name)
            if not m:
                continue
            pid = int(m.group(1))
            label = ENGINE_LABELS.get(m.group(4), m.group(4) or "其他引擎")
            rec = out.setdefault(pid, {"gpu": 0.0, "engines": {}, "vram": None})
            rec["engines"][label] = rec["engines"].get(label, 0.0) + max(0.0, float(value))
        for rec in out.values():
            rec["gpu"] = round(min(100.0, sum(rec["engines"].values())), 1)
        for name, value in mem.items():
            m = _MEM_RE.match(name)
            if not m:
                continue
            pid = int(m.group(1))
            rec = out.setdefault(pid, {"gpu": 0.0, "engines": {}, "vram": None})
            rec["vram"] = (rec["vram"] or 0) + max(0.0, float(value))
        return out

    def close(self):
        self.query.close()
