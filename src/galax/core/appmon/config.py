"""APP 监控中心配置（独立于主设置，避免污染 settings.json）"""
import json
import os
import threading

from .. import settings as settings_mod

DEFAULTS = {
    "enabled": True,
    "interval_ms": 1000,
    "keep_days": 7,
    "group_by_app": True,
    "hide_system": False,
    "auto_category": True,
    "overrides": {},                       # "chrome.exe": "浏览器"
    "custom_categories": [],               # 用户新增分类名
    "favorites": [],                       # 详情页默认展示的 exe
    "alerts": {
        "cpu": {"enabled": True, "value": 85, "seconds": 30},
        "gpu": {"enabled": True, "value": 95, "seconds": 20},
        "mem": {"enabled": True, "value": 4096, "seconds": 60},
        "vram": {"enabled": True, "value": 4096, "seconds": 30},
        "net": {"enabled": True, "value": 50, "seconds": 15},   # MB/s 合计上下行
        "hung": {"enabled": True, "value": 10, "seconds": 10},
    },
    "notify_tray": True,
}


class AmonConfig:
    _lock = threading.Lock()

    def __init__(self):
        self.path = os.path.join(settings_mod.data_dir(), "appmon.json")
        self.data = json.loads(json.dumps(DEFAULTS))
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                for k, v in d.items():
                    if k == "alerts" and isinstance(v, dict):
                        for mk, mv in v.items():
                            if mk in self.data["alerts"] and isinstance(mv, dict):
                                self.data["alerts"][mk].update(mv)
                    else:
                        self.data[k] = v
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

    def alert(self, key):
        return self.data["alerts"].get(key, {})


_cfg = None


def get_config():
    global _cfg
    if _cfg is None:
        _cfg = AmonConfig()
    return _cfg
