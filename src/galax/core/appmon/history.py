"""APP 监控历史存储（追加式二进制 + JSON）

本机 D: 卷上 SQLite 的写入会被静默丢弃（建表后 commit 文件被清空、查询报 no such table），
因此不依赖 SQLite，改用纯文件方案：
    apps.tsv             exe ↔ 数字 id 映射
    samples/YYYY-MM-DD.bin  30 秒聚合记录，定长 38 字节
    usage.json          按天累计的使用统计
    alerts.jsonl        报警历史

对外接口与原先的 SQLite 版保持一致，避免上层改动。
"""
import json
import math
import os
import struct
import threading
import time

from .. import settings as settings_mod

BUCKET = 30
_REC = struct.Struct("<IH8f")      # ts, app_id, cpu, mem, gpu, vram, disk_r, disk_w, net_up, net_down
_NAN = float("nan")


def _f(v):
    return _NAN if v is None else float(v)


def _u(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(v, 3)


class History:
    def __init__(self, base=None):
        root = base or os.path.join(settings_mod.data_dir(), "appmon")
        self.root = root
        self.dir = os.path.join(root, "samples")
        os.makedirs(self.dir, exist_ok=True)
        self._lock = threading.Lock()
        self._apps = {}           # key -> [id, exe, name]
        self._ids = {}            # id -> key
        self._next_id = 1
        self._load_apps()
        self._usage = {"days": {}}
        self._load_usage()
        self._handle_date = ""
        self._handle = None

    # ------------------------------------------------------------- 应用映射
    def _load_apps(self):
        path = os.path.join(self.root, "apps.tsv")
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) < 3:
                        continue
                    try:
                        aid = int(parts[0])
                    except ValueError:
                        continue
                    key = parts[1]
                    self._apps[key] = [aid, parts[2], parts[3] if len(parts) > 3 else parts[2]]
                    self._ids[aid] = key
                    self._next_id = max(self._next_id, aid + 1)
        except Exception:
            pass

    def _app_id(self, exe, name):
        key = (exe or name or "").lower()
        rec = self._apps.get(key)
        if rec:
            return rec[0]
        aid = self._next_id
        self._next_id += 1
        self._apps[key] = [aid, exe or key, name or exe or key]
        self._ids[aid] = key
        try:
            with open(os.path.join(self.root, "apps.tsv"), "a", encoding="utf-8") as f:
                f.write(f"{aid}\t{key}\t{exe or ''}\t{name or ''}\n")
        except Exception:
            pass
        return aid

    # ------------------------------------------------------------- 采样写入
    def _file_for(self, day):
        return os.path.join(self.dir, f"{day}.bin")

    def flush(self, bucket_ts, rows):
        """rows: [(exe, name, cpu, mem, gpu, vram, disk_r, disk_w, net_up, net_down)]"""
        if not rows:
            return
        day = time.strftime("%Y-%m-%d", time.localtime(bucket_ts))
        with self._lock:
            try:
                if day != self._handle_date:
                    if self._handle is not None:
                        self._handle.close()
                    self._handle = open(self._file_for(day), "ab", buffering=0)
                    self._handle_date = day
                buf = bytearray()
                for r in rows:
                    aid = self._app_id(r[0], r[1])
                    buf += _REC.pack(int(bucket_ts), aid, _f(r[2]), _f(r[3]), _f(r[4]),
                                     _f(r[5]), _f(r[6]), _f(r[7]), _f(r[8]), _f(r[9]))
                self._handle.write(buf)
            except Exception:
                pass

    # ------------------------------------------------------------- 使用统计
    def record_usage(self, day, exe, name, seconds, cpu, gpu, mem, net_up, net_down,
                     samples=1):
        with self._lock:
            days = self._usage.setdefault("days", {})
            bucket = days.setdefault(day, {})
            key = (exe or name or "").lower()
            u = bucket.get(key)
            if u is None:
                u = bucket[key] = {"name": name or exe, "exe": exe, "sec": 0.0, "cpu": 0.0,
                                   "gpu": 0.0, "mem": 0.0, "nu": 0.0, "nd": 0.0, "n": 0}
            u["sec"] += seconds or 0
            u["cpu"] += cpu or 0
            u["gpu"] += gpu or 0
            u["mem"] += mem or 0
            u["nu"] += net_up or 0
            u["nd"] += net_down or 0
            u["n"] += samples

    def _load_usage(self):
        try:
            with open(os.path.join(self.root, "usage.json"), "r", encoding="utf-8") as f:
                self._usage = json.load(f)
        except Exception:
            self._usage = {"days": {}}

    def save_usage(self):
        with self._lock:
            tmp = os.path.join(self.root, "usage.json.tmp")
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._usage, f, ensure_ascii=False)
                os.replace(tmp, os.path.join(self.root, "usage.json"))
            except Exception:
                pass

    def usage(self, day_from, day_to=None):
        days = self._usage.get("days", {})
        agg = {}
        with self._lock:
            for day, apps in list(days.items()):
                if day < day_from or (day_to and day > day_to):
                    continue
                for key, u in apps.items():
                    a = agg.get(key)
                    if a is None:
                        a = agg[key] = {"exe": u.get("exe") or key, "name": u.get("name") or key,
                                        "sec": 0.0, "cpu": 0.0, "gpu": 0.0, "mem": 0.0,
                                        "nu": 0.0, "nd": 0.0, "n": 0}
                    a["sec"] += u.get("sec", 0)
                    a["cpu"] += u.get("cpu", 0)
                    a["gpu"] += u.get("gpu", 0)
                    a["mem"] += u.get("mem", 0)
                    a["nu"] += u.get("nu", 0)
                    a["nd"] += u.get("nd", 0)
                    a["n"] += u.get("n", 0)
        rows = [(a["exe"], a["name"], a["sec"], a["cpu"], a["gpu"], a["mem"],
                 a["nu"], a["nd"], a["n"]) for a in agg.values()]
        rows.sort(key=lambda r: -(r[2] or 0))
        return rows

    # ------------------------------------------------------------- 曲线查询
    def series(self, exe, since):
        key = (exe or "").lower()
        rec = self._apps.get(key)
        if not rec:
            return []
        aid = rec[0]
        since = int(since)
        out = []
        day = time.strftime("%Y-%m-%d", time.localtime(max(since, time.time() - 7 * 86400)))
        today = time.strftime("%Y-%m-%d")
        # 依次扫描 since 起每天的文件
        start_day = time.strftime("%Y-%m-%d", time.localtime(since))
        for name in sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []:
            if not name.endswith(".bin"):
                continue
            d = name[:-4]
            if d < start_day or d > today:
                continue
            try:
                with open(os.path.join(self.dir, name), "rb") as f:
                    data = f.read()
            except Exception:
                continue
            n = len(data) // _REC.size
            for i in range(n):
                ts, rid, cpu, mem, gpu, vram, dr, dw, nu, nd = _REC.unpack_from(data, i * _REC.size)
                if rid != aid or ts < since:
                    continue
                out.append((ts, _u(cpu), _u(mem), _u(gpu), _u(vram), _u(dr), _u(dw),
                            _u(nu), _u(nd)))
        out.sort(key=lambda r: r[0])
        return out

    def known_apps(self, days=7):
        since_day = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
        counts = {}
        if not os.path.isdir(self.dir):
            return []
        for name in sorted(os.listdir(self.dir)):
            if not name.endswith(".bin") or name[:-4] < since_day:
                continue
            try:
                with open(os.path.join(self.dir, name), "rb") as f:
                    data = f.read()
            except Exception:
                continue
            for i in range(len(data) // _REC.size):
                rid = _REC.unpack_from(data, i * _REC.size)[1]
                counts[rid] = counts.get(rid, 0) + 1
        out = []
        for aid, c in counts.items():
            key = self._ids.get(aid)
            if not key:
                continue
            rec = self._apps[key]
            out.append((key, rec[2], c))
        out.sort(key=lambda r: -r[2])
        return out

    # ------------------------------------------------------------- 报警
    def _alerts_path(self):
        return os.path.join(self.root, "alerts.jsonl")

    def add_alert(self, exe, name, metric, value, level, message, ts=None):
        rec = {"ts": int(ts or time.time()), "exe": exe, "name": name, "metric": metric,
               "value": value, "level": level, "message": message}
        with self._lock:
            try:
                with open(self._alerts_path(), "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except Exception:
                pass

    def alerts(self, limit=300):
        path = self._alerts_path()
        if not os.path.isfile(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()[-int(limit):]
            out = []
            for line in lines:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                out.append((r.get("ts", 0), r.get("exe", ""), r.get("name", ""),
                            r.get("metric", ""), r.get("value"), r.get("level", "warn"),
                            r.get("message", "")))
            out.sort(key=lambda r: -r[0])
            return out
        except Exception:
            return []

    def clear_alerts(self):
        with self._lock:
            try:
                open(self._alerts_path(), "w", encoding="utf-8").close()
            except Exception:
                pass

    # ------------------------------------------------------------- 维护
    def purge(self, keep_days=7):
        if not os.path.isdir(self.dir):
            return
        cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - int(keep_days * 86400)))
        with self._lock:
            for name in os.listdir(self.dir):
                if name.endswith(".bin") and name[:-4] < cutoff:
                    try:
                        os.remove(os.path.join(self.dir, name))
                    except Exception:
                        pass
            days = self._usage.get("days", {})
            for day in list(days):
                if day < cutoff:
                    del days[day]

    def reset(self):
        with self._lock:
            if self._handle is not None:
                try:
                    self._handle.close()
                except Exception:
                    pass
                self._handle = None
                self._handle_date = ""
            for name in os.listdir(self.dir) if os.path.isdir(self.dir) else []:
                try:
                    os.remove(os.path.join(self.dir, name))
                except Exception:
                    pass
            self._usage = {"days": {}}
            self.save_usage()
            self.clear_alerts()

    def size_mb(self):
        total = 0
        for base, _, files in os.walk(self.root):
            for fn in files:
                try:
                    total += os.path.getsize(os.path.join(base, fn))
                except Exception:
                    pass
        return total / 1048576

    def close(self):
        with self._lock:
            if self._handle is not None:
                try:
                    self._handle.close()
                except Exception:
                    pass
                self._handle = None
            self.save_usage()


_history = None


def get_history():
    global _history
    if _history is None:
        _history = History()
    return _history
