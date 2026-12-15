"""日志：运行日志（文件）与操作事件（结构化，供界面展示/导出）"""
import json
import logging
import os
import threading
import time
from logging.handlers import RotatingFileHandler

from . import settings

_logger = None
_lock = threading.Lock()


def get_logger():
    global _logger
    if _logger:
        return _logger
    with _lock:
        if _logger:                      # 采集线程与界面线程可能同时首次取日志，避免重复挂 handler
            return _logger
        lg = logging.getLogger("galax")
        lg.setLevel(logging.DEBUG)
        lg.propagate = False
        if not lg.handlers:
            try:
                fh = RotatingFileHandler(os.path.join(settings.logs_dir(), "app.log"),
                                         maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
                fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
                fh.setLevel(logging.DEBUG)
                lg.addHandler(fh)
            except Exception:
                pass
            sh = logging.StreamHandler()
            sh.setLevel(logging.INFO)
            sh.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
            lg.addHandler(sh)
        _logger = lg
        return lg


def log(msg, level="info"):
    lg = get_logger()
    getattr(lg, level if level in ("info", "warning", "error", "debug") else "info")(msg)


EVENTS_FILE = "events.jsonl"


def _events_path():
    return os.path.join(settings.logs_dir(), EVENTS_FILE)


def events_path():
    """事件日志文件的绝对路径（供界面展示）"""
    return _events_path()


def app_log_path():
    return os.path.join(settings.logs_dir(), "app.log")


def event(category, message, level="info", detail=None):
    """记录一条可展示事件（超频/驱动/系统），并同步写运行日志"""
    rec = {
        "ts": time.time(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "category": category,
        "level": level,
        "message": message,
    }
    if detail:
        rec["detail"] = detail
    try:
        with open(_events_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
    log(f"[{category}] {message}" + (f" | {detail}" if detail else ""),
        "error" if level == "error" else "warning" if level == "warn" else "info")
    return rec


def read_events(limit=300, category=None):
    out = []
    p = _events_path()
    if not os.path.exists(p):
        return out
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if category and rec.get("category") != category:
                    continue
                out.append(rec)
    except Exception:
        return out
    return out[-limit:]


def trim_events(keep_days=30):
    p = _events_path()
    if not os.path.exists(p):
        return
    cutoff = time.time() - keep_days * 86400
    try:
        keep = []
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    if json.loads(line).get("ts", 0) >= cutoff:
                        keep.append(line)
                except Exception:
                    pass
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(keep) + ("\n" if keep else ""))
    except Exception:
        pass


def export_events(path, category=None):
    rows = read_events(limit=100000, category=category)
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["时间", "类别", "级别", "事件", "详情"])
        for r in rows:
            w.writerow([r.get("time"), r.get("category"), r.get("level"),
                        r.get("message"), r.get("detail", "")])
    return len(rows)