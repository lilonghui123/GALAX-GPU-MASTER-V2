"""APP 监控采集器

采集线程每秒做一轮：
    原生进程快照（CPU 时间 / 私有内存 / IO 计数）
    PDH GPU 引擎 + 专用显存
    TCP ESTATS 按进程流量（需管理员，否则 N/A）
    可见窗口标题与无响应检测
再由主线程聚合为“应用”、写入历史、评估报警。
"""
import collections
import os
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QThread, Signal

from .. import logbook, nvml_api
from . import classify, gpu as gpu_mod, history as history_mod
from . import netstat, winproc
from .alerts import AlertEngine
from .config import get_config


@dataclass
class ProcSample:
    pid: int
    ppid: int
    name: str
    exe: str
    cpu: float | None = None
    mem_mb: float | None = None
    gpu: float | None = None
    vram_mb: float | None = None
    disk_r: float | None = None
    disk_w: float | None = None
    net_up: float | None = None
    net_down: float | None = None
    created: float | None = None
    threads: int = 0
    protected: bool = False
    hung: bool = False
    title: str = ""
    category: str = "其他应用"
    engines: dict = field(default_factory=dict)


@dataclass
class AppSample:
    exe: str
    name: str
    pids: list = field(default_factory=list)
    count: int = 0
    cpu: float | None = None
    mem_mb: float | None = None
    gpu: float | None = None
    vram_mb: float | None = None
    disk_r: float | None = None
    disk_w: float | None = None
    net_up: float | None = None
    net_down: float | None = None
    uptime: float | None = None
    threads: int = 0
    protected: bool = False
    hung: bool = False
    title: str = ""
    category: str = "其他应用"
    engines: dict = field(default_factory=dict)
    power_w: float | None = None

    def as_dict(self):
        d = self.__dict__.copy()
        return d


class _Sampler(QThread):
    ready = Signal(dict)

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.interval = max(0.5, int(cfg.get("interval_ms", 1000)) / 1000.0)
        self._stop = False
        self.cpu_count = os.cpu_count() or 1
        self.prev = {}
        self.prev_ts = None
        self.gpu = None                      # 计数器在采集线程里建，别卡住主窗口
        self.net = netstat.NetSampler()
        self.nvml = nvml_api.get_nvml()

    def stop(self):
        self._stop = True

    def run(self):
        logbook.log("APP 监控采集线程启动", "appmon")
        try:
            # PdhAddEnglishCounterW 展开 GPU Engine(*)/GPU Process Memory(*) 全部实例
            # 需要 3~4 秒，放在主线程会把窗口出场时间拖长一倍以上，这里挪进线程
            if self.gpu is None:
                self.gpu = gpu_mod.GpuSampler()
                self.gpu.collect()
        except Exception as e:
            self.gpu = None
            logbook.log(f"GPU 性能计数器初始化失败：{e}", "warning")
        while not self._stop:
            started = time.time()
            try:
                self.ready.emit(self._sample(started))
            except Exception as e:
                logbook.log(f"APP 监控采集异常：{e}", "warning")
                self.ready.emit({"ts": started, "error": str(e), "apps": [], "procs": []})
            cost = time.time() - started
            end = time.time() + max(0.05, self.interval - cost)
            while not self._stop and time.time() < end:
                self.msleep(40)
        if self.gpu is not None:
            self.gpu.close()
        logbook.log("APP 监控采集线程退出", "appmon")

    # ------------------------------------------------------------------
    def _sample(self, now):
        dt = (now - self.prev_ts) if self.prev_ts else 0.0
        rows = winproc.snapshot()
        if self.gpu is not None:
            self.gpu.collect()
            gpu_map = self.gpu.snapshot() if self.gpu.ok else {}
        else:
            gpu_map = {}
        net_map, net_ok = self.net.poll()
        windows, hung_pids = winproc.window_map()

        next_prev = {}
        procs = []
        for r in rows:
            pid = r["pid"]
            prev = self.prev.get(pid)
            same = bool(prev) and prev.get("created") == r["created"]
            cpu = None
            if r["cpu_s"] is not None and dt > 0.05:
                if same and prev.get("cpu_s") is not None:
                    delta = max(0.0, r["cpu_s"] - prev["cpu_s"])
                    cpu = min(100.0, delta / dt / self.cpu_count * 100.0)
                else:
                    cpu = 0.0
            disk_r = disk_w = None
            if r["read_bytes"] is not None and dt > 0.05:
                if same and prev.get("read_bytes") is not None:
                    disk_r = max(0.0, (r["read_bytes"] - prev["read_bytes"]) / dt / 1048576)
                    disk_w = max(0.0, (r["write_bytes"] - prev["write_bytes"]) / dt / 1048576)
                else:
                    disk_r = disk_w = 0.0
            net = net_map.get(pid) if net_ok else None
            net_down = round(net[0] / dt / 1048576, 3) if (net and dt > 0.05) else (
                0.0 if net_ok else None)
            net_up = round(net[1] / dt / 1048576, 3) if (net and dt > 0.05) else (
                0.0 if net_ok else None)
            g = gpu_map.get(pid) or {}
            exe = r["exe"] or r["name"]
            procs.append(ProcSample(
                pid=pid, ppid=r["ppid"], name=r["name"], exe=exe, cpu=cpu,
                mem_mb=(round(r["private"] / 1048576, 1) if r["private"] is not None else None),
                gpu=(g.get("gpu") if g else (0.0 if self.gpu.ok else None)),
                vram_mb=(round(g["vram"] / 1048576, 1) if g.get("vram") else
                         (0.0 if self.gpu.ok else None)),
                disk_r=disk_r, disk_w=disk_w, net_up=net_up, net_down=net_down,
                created=r["created"], threads=r["threads"], protected=r["protected"],
                hung=pid in hung_pids, title=windows.get(pid, ""),
                category=classify.category_for(exe, r["name"], self.cfg)[0],
                engines=g.get("engines", {}),
            ))
            next_prev[pid] = {"created": r["created"], "cpu_s": r["cpu_s"],
                              "read_bytes": r["read_bytes"], "write_bytes": r["write_bytes"]}
        self.prev = next_prev
        self.prev_ts = now

        apps = self._group(procs)
        total_power = None
        vram_total = vram_used = None
        try:
            snap = self.nvml.snapshot(0) if self.nvml.ready else None
            if snap:
                total_power = snap.get("power")
                vram_total = snap.get("mem_total")
                vram_used = snap.get("mem_used")
        except Exception:
            pass
        gpu_sum = sum(a.gpu or 0 for a in apps)
        if total_power and gpu_sum > 0.5:
            for a in apps:
                if a.gpu:
                    a.power_w = round(total_power * a.gpu / gpu_sum, 1)

        return {
            "ts": now, "dt": dt, "took_ms": round((time.time() - now) * 1000, 1),
            "apps": apps, "procs": procs,
            "gpu_ok": self.gpu.ok, "gpu_error": self.gpu.error,
            "net_ok": net_ok, "net_reason": self.net.reason,
            "vram_total": vram_total, "vram_used": vram_used, "gpu_power": total_power,
        }

    @staticmethod
    def _group(procs):
        groups = {}
        for p in procs:
            if p.pid == 0 or p.name.lower() == "system idle process":
                continue
            key = (p.exe or p.name).lower()
            g = groups.get(key)
            if g is None:
                g = groups[key] = {
                    "exe": p.exe, "pids": [], "count": 0, "cpu": 0.0, "mem": 0.0,
                    "gpu": 0.0, "vram": 0.0, "dr": 0.0, "dw": 0.0, "nu": 0.0, "nd": 0.0,
                    "cpu_known": False, "mem_known": False, "gpu_known": False,
                    "vram_known": False, "net_known": False, "uptime": None,
                    "threads": 0, "protected": True, "hung": False, "title": "",
                    "category": p.category, "engines": {}, "best_mem": -1.0,
                }
            g["pids"].append(p.pid)
            g["count"] += 1
            g["threads"] += p.threads
            if p.cpu is not None:
                g["cpu"] += p.cpu
                g["cpu_known"] = True
            if p.mem_mb is not None:
                g["mem"] += p.mem_mb
                g["mem_known"] = True
            if p.gpu is not None:
                g["gpu"] += p.gpu
                g["gpu_known"] = True
            if p.vram_mb is not None:
                g["vram"] += p.vram_mb
                g["vram_known"] = True
            if p.net_down is not None:
                g["nd"] += p.net_down
                g["nu"] += p.net_up or 0
                g["net_known"] = True
            if p.disk_r is not None:
                g["dr"] += p.disk_r
                g["dw"] += p.disk_w or 0
            if not p.protected:
                g["protected"] = False
            if p.hung:
                g["hung"] = True
            if p.created:
                age = max(0.0, time.time() - p.created)
                g["uptime"] = age if g["uptime"] is None else max(g["uptime"], age)
            if p.title and len(p.title) > len(g["title"]):
                g["title"] = p.title
            if (p.mem_mb or 0) > g["best_mem"]:
                g["best_mem"] = p.mem_mb or 0
                g["category"] = p.category
            for eng, val in (p.engines or {}).items():
                g["engines"][eng] = g["engines"].get(eng, 0.0) + val

        out = []
        for key, g in groups.items():
            name = winproc.display_name(g["exe"], os.path.basename(g["exe"] or key))
            if name.lower().endswith(".exe"):
                name = name[:-4]
            out.append(AppSample(
                exe=g["exe"] or key, name=name, pids=sorted(g["pids"]), count=g["count"],
                cpu=round(min(100.0, g["cpu"]), 1) if g["cpu_known"] else None,
                mem_mb=round(g["mem"], 1) if g["mem_known"] else None,
                gpu=round(min(100.0, g["gpu"]), 1) if g["gpu_known"] else None,
                vram_mb=round(g["vram"], 1) if g["vram_known"] else None,
                disk_r=round(g["dr"], 2), disk_w=round(g["dw"], 2),
                net_up=round(g["nu"], 3) if g["net_known"] else None,
                net_down=round(g["nd"], 3) if g["net_known"] else None,
                uptime=g["uptime"], threads=g["threads"], protected=g["protected"],
                hung=g["hung"], title=g["title"],
                category=g["category"], engines={k: round(v, 1) for k, v in g["engines"].items()},
            ))
        out.sort(key=lambda a: -(a.cpu or 0))
        return out


class AppMonitor(QObject):
    """对外唯一的监控入口（页面通过 amon() 取用）"""
    updated = Signal(dict)
    alerts = Signal(list)
    state_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cfg = get_config()
        self.history = history_mod.get_history()
        self.engine = AlertEngine(self.cfg)
        self.sampler = None
        self.running = False
        self.latest = {}
        self.rings = {}
        self._bucket_ts = 0
        self._bucket = {}
        self._usage = {}
        self.last_error = ""
        self.net_ok = False
        self.net_reason = ""
        self.gpu_ok = False
        self.history.purge(int(self.cfg.get("keep_days", 7)))

    # ------------------------------------------------------------- 生命周期
    def start(self):
        if self.running:
            return
        self.sampler = _Sampler(self.cfg, self)
        self.sampler.ready.connect(self._on_payload)
        self.sampler.start()
        self.running = True
        self.state_changed.emit(True)

    def stop(self):
        if self.sampler is not None:
            self.sampler.stop()
            self.sampler.wait(1500)
            self.sampler = None
        self.running = False
        self.state_changed.emit(False)

    def restart(self):
        self.stop()
        self.start()

    def set_interval(self, ms):
        ms = max(500, int(ms))
        self.cfg.set("interval_ms", ms)
        if self.sampler is not None:
            self.sampler.interval = ms / 1000.0

    # ------------------------------------------------------------- 数据
    def _on_payload(self, p):
        if p.get("error"):
            self.last_error = p["error"]
            self.updated.emit(p)
            return
        self.last_error = ""
        self.net_ok = p.get("net_ok", False)
        self.net_reason = p.get("net_reason", "")
        self.gpu_ok = p.get("gpu_ok", False)
        apps = p.get("apps", [])
        ts = p["ts"]
        self.latest = p

        ring_len = max(600, int(3600000 / max(500, int(self.cfg.get("interval_ms", 1000)))))
        keep = set()
        for a in apps:
            key = a.exe.lower()
            keep.add(key)
            ring = self.rings.get(key)
            if ring is None or ring.maxlen != ring_len:
                old = list(ring) if ring is not None else []
                ring = collections.deque(old, maxlen=ring_len)
                self.rings[key] = ring
            ring.append((ts, a.cpu, a.mem_mb, a.gpu, a.vram_mb,
                         (a.disk_r or 0) + (a.disk_w or 0),
                         (a.net_up or 0) + (a.net_down or 0) if self.net_ok else None))
            self._accumulate(a, p.get("dt") or 0)
        for key in list(self.rings):
            if key not in keep and self.rings[key]:
                self.rings[key].append((ts, None, None, None, None, None, None))

        triggered = self.engine.evaluate(
            [a.as_dict() for a in apps], now=ts,
            vram_free_mb=(p["vram_total"] - p["vram_used"]) if p.get("vram_total") else None,
            total_vram_mb=p.get("vram_total"))
        for t in triggered:
            self.history.add_alert(t["exe"], t["name"], t["metric"], t["value"],
                                   t["level"], t["message"], t["ts"])
        if triggered:
            self.alerts.emit(triggered)
        self.updated.emit(p)

    def _accumulate(self, app, dt):
        bucket_ts = int(time.time()) // 30 * 30
        if bucket_ts != self._bucket_ts:
            self._flush_bucket()
            self._bucket_ts = bucket_ts
        key = app.exe.lower()
        rec = self._bucket.get(key)
        if rec is None:
            rec = self._bucket[key] = {"name": app.name, "n": 0, "cpu": 0.0, "mem": 0.0,
                                       "gpu": 0.0, "vram": 0.0, "dr": 0.0, "dw": 0.0,
                                       "nu": 0.0, "nd": 0.0, "cpu_k": False, "mem_k": False,
                                       "gpu_k": False, "vram_k": False, "net_k": False}
        rec["n"] += 1
        if app.cpu is not None:
            rec["cpu"] += app.cpu
            rec["cpu_k"] = True
        if app.mem_mb is not None:
            rec["mem"] += app.mem_mb
            rec["mem_k"] = True
        if app.gpu is not None:
            rec["gpu"] += app.gpu
            rec["gpu_k"] = True
        if app.vram_mb is not None:
            rec["vram"] += app.vram_mb
            rec["vram_k"] = True
        if app.net_down is not None:
            rec["nu"] += app.net_up or 0
            rec["nd"] += app.net_down or 0
            rec["net_k"] = True
        rec["dr"] += app.disk_r or 0
        rec["dw"] += app.disk_w or 0

        day = time.strftime("%Y-%m-%d")
        if not (app.title or (app.cpu or 0) >= 0.5):
            return                       # 无窗口且几乎不占 CPU 的后台服务不计入“使用时长”
        u = self._usage.get((day, key))
        if u is None:
            u = self._usage[(day, key)] = {"name": app.name, "sec": 0.0, "cpu": 0.0,
                                           "gpu": 0.0, "mem": 0.0, "nu": 0.0, "nd": 0.0,
                                           "n": 0}
        u["n"] += 1
        u["sec"] += max(0.0, dt)
        u["cpu"] += app.cpu or 0
        u["gpu"] += app.gpu or 0
        u["mem"] += app.mem_mb or 0
        u["nu"] += (app.net_up or 0) * max(0.0, dt)
        u["nd"] += (app.net_down or 0) * max(0.0, dt)

    def _flush_bucket(self):
        if not self._bucket:
            return
        rows = []
        for key, r in self._bucket.items():
            if not r["n"]:
                continue
            n = r["n"]
            rows.append((key, r["name"],
                         round(r["cpu"] / n, 1) if r["cpu_k"] else None,
                         round(r["mem"] / n, 1) if r["mem_k"] else None,
                         round(r["gpu"] / n, 1) if r["gpu_k"] else None,
                         round(r["vram"] / n, 1) if r["vram_k"] else None,
                         round(r["dr"] / n, 2), round(r["dw"] / n, 2),
                         round(r["nu"] / n, 3) if r["net_k"] else None,
                         round(r["nd"] / n, 3) if r["net_k"] else None))
        self._bucket = {}
        try:
            self.history.flush(self._bucket_ts, rows)
            for (day, key), u in list(self._usage.items()):
                self.history.record_usage(day, key, u["name"], u["sec"], u["cpu"], u["gpu"],
                                          u["mem"], u["nu"], u["nd"], samples=u["n"])
            self._usage = {}
            self.history.save_usage()
        except Exception as e:
            logbook.log(f"APP 监控历史写入失败：{e}", "warning")

    def flush(self):
        self._flush_bucket()

    # ------------------------------------------------------------- 查询
    def apps(self):
        return self.latest.get("apps", [])

    def procs(self):
        return self.latest.get("procs", [])

    def app_by_exe(self, exe):
        key = (exe or "").lower()
        for a in self.apps():
            if a.exe.lower() == key:
                return a
        return None

    def series(self, exe, seconds=3600):
        """详情页曲线：1 小时内用内存环，更长用历史库"""
        key = (exe or "").lower()
        ring = self.rings.get(key)
        now = time.time()
        if ring and seconds <= 3600:
            return [(t, c, m, g, v, d, n) for (t, c, m, g, v, d, n) in ring
                    if t >= now - seconds]
        rows = self.history.series(key, now - seconds)
        return [(r[0], r[1], r[2], r[3], r[4], (r[5] or 0) + (r[6] or 0),
                 (r[7] or 0) + (r[8] or 0) if r[7] is not None else None) for r in rows]

    def reset_history(self):
        self.rings.clear()
        self._bucket.clear()
        self._usage.clear()
        self.engine.reset()
        self.history.reset()

    def shutdown(self):
        self.flush()
        self.stop()
        self.history.purge(int(self.cfg.get("keep_days", 7)))


_amon = None


def amon():
    global _amon
    if _amon is None:
        _amon = AppMonitor()
    return _amon
