"""阈值报警：持续时长判定 + 冷却，避免刷屏"""
import time

METRIC_LABEL = {
    "cpu": "CPU 占用",
    "gpu": "GPU 占用",
    "mem": "内存占用",
    "vram": "显存占用",
    "net": "网络吞吐",
    "hung": "无响应",
    "vram_low": "显存余量",
}
METRIC_UNIT = {"cpu": "%", "gpu": "%", "mem": " MB", "vram": " MB", "net": " MB/s",
               "hung": " 秒", "vram_low": " MB"}


class AlertEngine:
    def __init__(self, cfg, cooldown=300):
        self.cfg = cfg
        self.cooldown = cooldown
        self._since = {}
        self._last = {}

    def reset(self):
        self._since.clear()
        self._last.clear()

    def _rule(self, key):
        r = self.cfg.alert(key)
        return r if r.get("enabled") else None

    def evaluate(self, apps, now=None, vram_free_mb=None, total_vram_mb=None):
        """apps: 聚合后的应用列表（dict）；返回本次新触发的报警列表"""
        now = now or time.time()
        out = []
        active = set()
        for app in apps:
            exe = app.get("exe") or app.get("name")
            checks = []
            rule = self._rule("cpu")
            if rule and app.get("cpu") is not None:
                checks.append(("cpu", float(app["cpu"]), rule))
            rule = self._rule("gpu")
            if rule and app.get("gpu") is not None:
                checks.append(("gpu", float(app["gpu"]), rule))
            rule = self._rule("mem")
            if rule and app.get("mem") is not None:
                checks.append(("mem", float(app["mem"]), rule))
            rule = self._rule("vram")
            if rule and app.get("vram") is not None:
                checks.append(("vram", float(app["vram"]), rule))
            rule = self._rule("net")
            if rule and app.get("net_up") is not None and app.get("net_down") is not None:
                checks.append(("net", (float(app["net_up"]) + float(app["net_down"])),
                               rule))
            for metric, value, rule in checks:
                key = (exe, metric)
                if value < float(rule.get("value", 1e9)):
                    self._since.pop(key, None)
                    continue
                active.add(key)
                start = self._since.setdefault(key, now)
                if now - start < float(rule.get("seconds", 0)):
                    continue
                last = self._last.get(key, 0)
                if now - last < self.cooldown:
                    continue
                self._last[key] = now
                level = "danger" if value >= float(rule.get("value", 0)) * 1.15 else "warn"
                label = METRIC_LABEL.get(metric, metric)
                unit = METRIC_UNIT.get(metric, "")
                out.append({
                    "ts": int(now), "exe": exe, "name": app.get("name") or exe,
                    "metric": metric, "value": round(value, 1), "level": level,
                    "message": (f"{app.get('name') or exe} {label}持续 {value:.0f}{unit}"
                                f"（阈值 {rule.get('value')}{unit}，"
                                f"持续 {rule.get('seconds')} 秒）"),
                })

            rule = self._rule("hung")
            if rule and app.get("hung"):
                key = (exe, "hung")
                active.add(key)
                start = self._since.setdefault(key, now)
                if now - start >= float(rule.get("seconds", 10)):
                    last = self._last.get(key, 0)
                    if now - last >= self.cooldown:
                        self._last[key] = now
                        out.append({
                            "ts": int(now), "exe": exe, "name": app.get("name") or exe,
                            "metric": "hung", "value": round(now - start, 0), "level": "danger",
                            "message": f"{app.get('name') or exe} 已无响应 {int(now - start)} 秒",
                        })
            else:
                self._since.pop((exe, "hung"), None)

        # 清理消失的应用状态，避免长期堆积
        for key in list(self._since):
            if key[1] != "vram_low" and key not in active and key[0] not in {
                    (a.get("exe") or a.get("name")) for a in apps}:
                self._since.pop(key, None)

        # 全局显存余量
        if vram_free_mb is not None and total_vram_mb:
            key = ("系统", "vram_low")
            if vram_free_mb < max(512.0, total_vram_mb * 0.03):
                start = self._since.setdefault(key, now)
                last = self._last.get(key, 0)
                if now - start >= 15 and now - last >= self.cooldown:
                    self._last[key] = now
                    out.append({
                        "ts": int(now), "exe": "系统", "name": "显存",
                        "metric": "vram_low", "value": round(vram_free_mb, 0), "level": "danger",
                        "message": f"显存余量仅 {vram_free_mb:.0f} MB，可能出现卡顿或掉帧",
                    })
            else:
                self._since.pop(key, None)
        return out
