"""游戏管理：启动、运行时监控、会话记录与对比"""
import datetime
import os
import shutil
import subprocess
import threading
import time

from . import logbook, nvml_api, settings

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


def exe_name(path):
    return os.path.basename(path).lower() if path else ""


def pretty_name(path):
    base = os.path.splitext(os.path.basename(path or ""))[0]
    return base.replace("_", " ").replace("-", " ")


class GameLibrary:
    def __init__(self):
        self.cfg = settings.get_settings()
        self.games = self.cfg.get("games", []) or []
        self.active = None          # {game, start, samples:[], peak...}
        self.fps = None
        self._fps_proc = None
        self._lock = threading.Lock()

    # -------------------------------------------------------------- 库管理
    def save(self):
        self.cfg.set("games", self.games)

    def add(self, path):
        if not path or not os.path.exists(path):
            return None, "文件不存在"
        if any(g.get("path", "").lower() == path.lower() for g in self.games):
            return None, "该游戏已在列表中"
        g = {"name": pretty_name(path), "path": path, "added": time.time(),
             "sessions": [], "playtime": 0}
        self.games.append(g)
        self.save()
        logbook.event("game", f"添加游戏：{g['name']}", detail=path)
        return g, "已添加"

    def remove(self, path):
        self.games = [g for g in self.games if g.get("path") != path]
        self.save()
        logbook.event("game", f"移除游戏：{os.path.basename(path)}")

    def get(self, path):
        for g in self.games:
            if g.get("path") == path:
                return g
        return None

    # -------------------------------------------------------------- 运行
    def launch(self, path):
        """真实启动游戏进程，并开始会话记录"""
        if not os.path.exists(path):
            return False, "游戏文件不存在，可能已被移动或删除"
        try:
            workdir = os.path.dirname(path)
            subprocess.Popen([path], cwd=workdir, close_fds=True)
            self.begin_session(path)
            logbook.event("game", f"启动游戏：{os.path.basename(path)}", detail=path)
            return True, "游戏已启动，正在记录性能数据"
        except Exception as e:
            logbook.event("game", f"启动失败：{e}", "error")
            return False, f"启动失败：{e}"

    def begin_session(self, path):
        g = self.get(path) or {"name": pretty_name(path), "path": path, "sessions": [],
                               "playtime": 0}
        if g not in self.games:
            self.games.append(g)
            self.save()
        with self._lock:
            self.active = {"path": path, "name": g["name"], "start": time.time(),
                           "samples": 0, "util_sum": 0.0, "temp_max": None,
                           "power_max": None, "clock_max": None, "fps_sum": 0.0,
                           "fps_n": 0, "mem_max": None}
        self.start_fps(path)

    def sample(self, s):
        with self._lock:
            a = self.active
            if not a:
                return
            a["samples"] += 1
            if s.get("gpu_util") is not None:
                a["util_sum"] += s["gpu_util"]
            for key, skipl in (("temp", "temp_max"), ("power", "power_max"),
                               ("clock_core", "clock_max"), ("mem_used", "mem_max")):
                v = s.get(key)
                if v is not None:
                    a[skipl] = max(a[skipl] or 0, v)
            if self.fps:
                a["fps_sum"] += self.fps
                a["fps_n"] += 1

    def end_session(self):
        with self._lock:
            a = self.active
            self.active = None
            if not a:
                return None
        self.stop_fps()
        dur = time.time() - a["start"]
        rec = {
            "start": datetime.datetime.fromtimestamp(a["start"]).strftime("%Y-%m-%d %H:%M"),
            "duration": int(dur),
            "samples": a["samples"],
            "avg_util": round(a["util_sum"] / a["samples"], 1) if a["samples"] else None,
            "temp_max": a["temp_max"],
            "power_max": a["power_max"],
            "clock_max": a["clock_max"],
            "mem_max": a["mem_max"],
            "avg_fps": round(a["fps_sum"] / a["fps_n"], 1) if a["fps_n"] else None,
        }
        g = self.get(a["path"])
        if g is None:
            g = {"name": a["name"], "path": a["path"], "sessions": [], "playtime": 0}
            self.games.append(g)
        g["sessions"].append(rec)
        g["playtime"] = g.get("playtime", 0) + int(dur)
        self.save()
        logbook.event("game", f"结束会话：{g['name']}",
                      detail=f"时长 {int(dur)} 秒，峰值温度 {rec['temp_max']} °C")
        return rec

    def running_game(self):
        """通过 NVML 图形进程 + psutil 判断已添加的游戏是否正在运行"""
        nv = nvml_api.get_nvml()
        if not nv.ready or psutil is None:
            return None
        try:
            procs = nv.snapshot(0).get("processes", [])
        except Exception:
            return None
        for p in procs:
            try:
                proc = psutil.Process(p["pid"])
                exe = proc.exe().lower()
            except Exception:
                continue
            for g in self.games:
                gp = (g.get("path") or "").lower()
                if gp and (exe == gp or os.path.basename(exe) == os.path.basename(gp)):
                    return g
        return None

    def watched_pids(self):
        """返回游戏中进程的 PID 集合（用于显示运行时 GPU 状态）"""
        nv = nvml_api.get_nvml()
        if not nv.ready or psutil is None:
            return []
        out = []
        try:
            for p in nv.snapshot(0).get("processes", []):
                try:
                    nm = psutil.Process(p["pid"]).name()
                except Exception:
                    nm = "?"
                out.append({"pid": p["pid"], "name": nm, "mem_mb": p.get("mem_mb")})
        except Exception:
            pass
        return out

    # -------------------------------------------------------------- FPS
    def presentmon_path(self):
        root = settings.app_root() if hasattr(settings, "app_root") else "."
        cands = [os.path.join(root, "tools", "PresentMon.exe"),
                 os.path.join(root, "PresentMon.exe"),
                 shutil.which("PresentMon.exe") or ""]
        return next((c for c in cands if c and os.path.exists(c)), None)

    def fps_available(self):
        return self.presentmon_path() is not None

    def start_fps(self, game_path):
        pm = self.presentmon_path()
        if not pm:
            self.fps = None
            return False
        try:
            name = os.path.basename(game_path)
            self._fps_proc = subprocess.Popen(
                [pm, "--process_name", name, "--output_stdout", "--stop_existing_session",
                 "--terminate_on_proc_exit", "--no_console_stats"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                creationflags=0x08000000)
            threading.Thread(target=self._read_fps, daemon=True).start()
            logbook.event("game", f"FPS 采集已启动（PresentMon）：{name}")
            return True
        except Exception as e:
            logbook.log(f"PresentMon 启动失败：{e}", "warning")
            self._fps_proc = None
            return False

    def _read_fps(self):
        p = self._fps_proc
        if not p or not p.stdout:
            return
        header = None
        idx = None
        self._fps_ok = True
        try:
            for line in p.stdout:
                line = line.strip()
                if not line:
                    continue
                if header is None:
                    parts = line.split(",")
                    header = [x.strip() for x in parts]
                    if "msBetweenPresents" in header:
                        idx = header.index("msBetweenPresents")
                    continue
                if idx is None:
                    continue
                parts = line.split(",")
                if len(parts) > idx:
                    try:
                        ms = float(parts[idx])
                        if ms > 0:
                            self.fps = 1000.0 / ms
                    except ValueError:
                        pass
        except Exception:
            pass

    def stop_fps(self):
        if self._fps_proc:
            try:
                self._fps_proc.terminate()
            except Exception:
                pass
            self._fps_proc = None
        self.fps = None

    # -------------------------------------------------------------- 对比
    def comparison(self):
        """所有会话的横向对比（真实记录）"""
        rows = []
        for g in self.games:
            for s in g.get("sessions", []):
                rows.append({
                    "game": g["name"], "start": s.get("start"),
                    "duration": s.get("duration"), "avg_util": s.get("avg_util"),
                    "temp_max": s.get("temp_max"), "power_max": s.get("power_max"),
                    "avg_fps": s.get("avg_fps"), "clock_max": s.get("clock_max"),
                })
        rows.sort(key=lambda r: r.get("start") or "", reverse=True)
        return rows