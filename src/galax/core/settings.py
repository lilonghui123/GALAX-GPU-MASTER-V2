"""配置与路径：便携版与安装版共用，优先使用程序目录"""
import json
import os
import sys
import threading

APP_DIR_NAME = "GALAX GPU MASTER"


def app_root():
    """程序所在目录（PyInstaller onefile 时为 exe 目录）"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


_PORTABLE_CACHE = None


def is_portable():
    """程序目录可写即视为便携。

    结果在进程内缓存：每次调用都要在程序目录里写一个探针文件再删掉，遇到杀毒
    软件实时扫描或机械盘，单次就要几百毫秒；而 data_dir()/logs_dir() 一页里
    会连着调好几次，缓存后只在启动时探一次。
    """
    global _PORTABLE_CACHE
    if _PORTABLE_CACHE is not None:
        return _PORTABLE_CACHE
    root = app_root()
    if os.path.exists(os.path.join(root, "portable.flag")):
        _PORTABLE_CACHE = True
        return True
    try:
        probe = os.path.join(root, ".writetest")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("1")
        os.remove(probe)
        _PORTABLE_CACHE = True
    except Exception:
        _PORTABLE_CACHE = False
    return _PORTABLE_CACHE


def data_dir():
    if is_portable():
        d = os.path.join(app_root(), "data")
    else:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def logs_dir():
    if is_portable():
        d = os.path.join(app_root(), "logs")
    else:
        d = os.path.join(data_dir(), "logs")
    os.makedirs(d, exist_ok=True)
    return d


def backups_dir():
    d = os.path.join(data_dir(), "backups")
    os.makedirs(d, exist_ok=True)
    return d


DEFAULTS = {
    "poll_ms": 1000,
    "history_points": 300,
    "appearance": "system",
    "start_with_windows": False,
    "minimize_to_tray": True,
    "close_to_tray": False,
    "tray_show_metrics": True,
    "notify_events": True,
    "keep_days": 30,
    "accent": "cyan",
    "temperature_unit": "C",
    "driver_update_url": "",
    "auto_check_update": True,
    "games": [],
    "profiles": {},
    "active_profile": "均衡模式",
    "monitor_series": ["temp", "util", "clock_core", "power"],
    "update_manifest": "",
    "last_driver_check": None,
}


class Settings:
    _lock = threading.Lock()

    def __init__(self):
        self.path = os.path.join(data_dir(), "settings.json")
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                self.data.update(d)
        except Exception:
            pass

    def save(self):
        with self._lock:
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
            except Exception:
                pass

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key, value, save=True):
        self.data[key] = value
        if save:
            self.save()


_settings = None


def get_settings():
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings