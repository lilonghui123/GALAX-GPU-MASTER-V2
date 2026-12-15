"""系统工具：开机启动、进程、显卡异常/冲突检测、软件更新"""
import datetime
import json
import os
import subprocess
import urllib.request
import winreg

from . import hardware, logbook, nvml_api, settings, tuning

NO_WINDOW = 0x08000000
RUN_KEYS = [
    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "当前用户"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"Software\Microsoft\Windows\CurrentVersion\Run", "所有用户"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "所有用户(32位)"),
]
STARTUP_DIRS = [
    os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"),
    os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"),
]


# ---------------------------------------------------------------- 开机启动
def list_startup():
    items = []
    for hive, key, scope in RUN_KEYS:
        try:
            with winreg.OpenKey(hive, key) as k:
                i = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    items.append({"name": name, "cmd": value, "scope": scope,
                                  "type": "registry", "enabled": True,
                                  "where": key,
                                  "hive": "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM"})
        except OSError:
            continue
    for d in STARTUP_DIRS:
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.lower().endswith((".lnk", ".exe", ".bat")):
                items.append({"name": os.path.splitext(fn)[0], "cmd": os.path.join(d, fn),
                              "scope": "启动文件夹", "type": "folder", "enabled": True,
                              "where": d, "file": fn})
            elif fn.lower().endswith(".disabled"):
                items.append({"name": os.path.splitext(os.path.splitext(fn)[0])[0],
                              "cmd": os.path.join(d, fn), "scope": "启动文件夹",
                              "type": "folder", "enabled": False, "where": d, "file": fn})
    return items


DISABLED_KEY = r"Software\GALAX GPUMaster\DisabledRun"


def set_startup_enabled(item, enabled):
    """注册表项：写入/移出 GALAX 备份键；启动文件夹：重命名 .disabled"""
    try:
        if item["type"] == "registry":
            hive = winreg.HKEY_CURRENT_USER if item["hive"] == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            with winreg.OpenKey(hive, item["where"], 0, winreg.KEY_ALL_ACCESS) as k:
                if enabled:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DISABLED_KEY, 0,
                                        winreg.KEY_ALL_ACCESS) as dk:
                        try:
                            value = winreg.QueryValueEx(dk, item["name"])[0]
                        except OSError:
                            return False, "未找到被禁用的启动项备份"
                    winreg.SetValueEx(k, item["name"], 0, winreg.REG_SZ, value)
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DISABLED_KEY, 0,
                                        winreg.KEY_ALL_ACCESS) as dk:
                        winreg.DeleteValue(dk, item["name"])
                else:
                    value = winreg.QueryValueEx(k, item["name"])[0]
                    winreg.DeleteValue(k, item["name"])
                    try:
                        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, DISABLED_KEY, 0,
                                                winreg.KEY_ALL_ACCESS) as dk:
                            winreg.SetValueEx(dk, item["name"], 0, winreg.REG_SZ, value)
                    except OSError:
                        pass
        else:
            path = item["cmd"]
            if enabled:
                new = path[:-len(".disabled")] if path.lower().endswith(".disabled") else path
                os.rename(path, new)
            else:
                os.rename(path, path + ".disabled")
        logbook.event("system", f"{'启用' if enabled else '禁用'}开机启动：{item['name']}")
        return True, "已更新"
    except PermissionError:
        return False, "权限不足：修改所有用户的启动项需要管理员权限"
    except Exception as e:
        return False, f"操作失败：{e}"


def add_self_to_startup(exe_path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEYS[0][1], 0,
                            winreg.KEY_ALL_ACCESS) as k:
            winreg.SetValueEx(k, "GALAX GPU MASTER", 0, winreg.REG_SZ, f'"{exe_path}" --minimized')
        logbook.event("system", "已添加开机启动")
        return True, "已加入开机启动"
    except Exception as e:
        return False, f"设置失败：{e}"


def remove_self_from_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEYS[0][1], 0,
                            winreg.KEY_ALL_ACCESS) as k:
            winreg.DeleteValue(k, "GALAX GPU MASTER")
        return True, "已取消开机启动"
    except FileNotFoundError:
        return True, "未设置开机启动"
    except Exception as e:
        return False, f"取消失败：{e}"


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEYS[0][1]) as k:
            winreg.QueryValueEx(k, "GALAX GPU MASTER")
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- 进程
def gpu_processes():
    """进程列表 + GPU 显存占用（来自 NVML）。

    进程表走一次 tasklist 调用（约 0.2 秒）。原来用 psutil.process_iter 逐个进程
    读 exe / username，四百多个进程要 1.4 秒以上，而这些字段界面上根本不显示，
    属于纯浪费——每次点开「系统工具」都要重算一遍，就是那一下卡顿的来源。
    """
    nv = nvml_api.get_nvml()
    gpu_map = {}
    if nv.ready:
        try:
            for p in nv.snapshot(0).get("processes", []):
                gpu_map[p["pid"]] = p.get("mem_mb")
        except Exception:
            pass

    rows = _tasklist_rows()
    if not rows:                       # tasklist 不可用时退回 psutil
        rows = _psutil_rows()
    for r in rows:
        r["gpu_mb"] = gpu_map.get(r["pid"])
    rows.sort(key=lambda r: (r["gpu_mb"] is None, -(r["gpu_mb"] or 0), -r["rss_mb"]))
    return rows


def _tasklist_rows():
    try:
        p = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                           timeout=20, creationflags=NO_WINDOW, encoding="mbcs",
                           errors="ignore")
        out = p.stdout or ""
    except Exception:
        return []
    rows = []
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        parts = line.strip('"').split('","')
        if len(parts) < 5:
            continue
        name, pid_s, _sess, _idx, mem_s = parts[0], parts[1], parts[2], parts[3], parts[4]
        try:
            pid = int(pid_s)
        except ValueError:
            continue
        kb = 0
        digits = "".join(ch for ch in mem_s if ch.isdigit())
        if digits:
            kb = int(digits)
        rows.append({"pid": pid, "name": name[:-4] if name.lower().endswith(".exe") else name,
                     "rss_mb": round(kb / 1024, 1),
                     "gpu_mb": None, "exe": "", "user": ""})
    return rows


def _psutil_rows():
    try:
        import psutil
    except Exception:
        return []
    rows = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = p.info
            mem = info.get("memory_info")
            rows.append({"pid": info["pid"], "name": info.get("name") or "?",
                         "rss_mb": round(mem.rss / 1048576, 1) if mem else 0,
                         "gpu_mb": None, "exe": "", "user": ""})
        except Exception:
            continue
    return rows


def kill_process(pid):
    try:
        import psutil
        p = psutil.Process(pid)
        name = p.name()
        p.terminate()
        try:
            p.wait(timeout=3)
        except Exception:
            p.kill()
        logbook.event("system", f"结束进程：{name} (PID {pid})", "warn")
        return True, f"已结束 {name}"
    except Exception as e:
        return False, f"结束失败：{e}"


# ---------------------------------------------------------------- 检测
def detect_conflicts():
    """显卡冲突/异常检测：多显示适配器、驱动服务、事件日志"""
    results = []
    idt = hardware.get_identity()
    controllers = hardware.wmi_video_controllers()
    nvidia = [c for c in controllers if c["is_nvidia"]]
    others = [c for c in controllers if not c["is_nvidia"]]

    results.append({
        "name": "NVIDIA 显示适配器数量",
        "ok": len(nvidia) == 1,
        "detail": f"检测到 {len(nvidia)} 个" + ("（正常）" if len(nvidia) == 1 else "，多卡或重复安装可能导致驱动异常"),
        "level": "ok" if len(nvidia) == 1 else "warn",
    })
    if others:
        names = "、".join(c["name"] for c in others)
        results.append({
            "name": "第三方/虚拟显示适配器",
            "ok": False,
            "detail": f"{names} —— 虚拟显示器/串流软件可能与显卡驱动抢占显示资源",
            "level": "warn",
        })
    else:
        results.append({"name": "第三方/虚拟显示适配器", "ok": True,
                        "detail": "未发现", "level": "ok"})

    # 驱动服务状态
    try:
        p = subprocess.run(["sc", "query", "nvlddmkm"], capture_output=True, text=True,
                           timeout=15, creationflags=NO_WINDOW, encoding="utf-8", errors="ignore")
        out = (p.stdout or "").upper()
        running = "RUNNING" in out
        results.append({"name": "NVIDIA 内核驱动服务", "ok": running,
                        "detail": "nvlddmkm 运行中" if running else "nvlddmkm 未运行或不存在",
                        "level": "ok" if running else "danger"})
    except Exception as e:
        results.append({"name": "NVIDIA 内核驱动服务", "ok": False,
                        "detail": f"查询失败：{e}", "level": "warn"})

    # 事件日志
    events = _driver_events()
    results.append({
        "name": "近期显示驱动错误（7 天）", "ok": not events,
        "detail": "未发现 TDR/驱动崩溃记录" if not events else f"发现 {len(events)} 条，最近一条：{events[0]}",
        "level": "ok" if not events else "danger",
    })

    # 温度/功耗
    s = nvml_api.get_nvml().snapshot(0) if nvml_api.get_nvml().ready else None
    if s:
        t = s.get("temp")
        thr = s.get("temp_slowdown") or 90
        results.append({"name": "当前温度", "ok": t is None or t < thr - 8,
                        "detail": f"{t} °C（降频阈值 {thr} °C）", "level": "ok" if (t or 0) < thr - 8 else "warn"})
        pl, pmax = s.get("power_limit"), s.get("power_max")
        if pl and pmax:
            results.append({"name": "功耗上限设置", "ok": abs(pl - pmax) < 0.5 or pl >= (s.get("power_min") or 0),
                            "detail": f"{pl} W / 范围 {s.get('power_min')}–{pmax} W",
                            "level": "ok"})
    # 权限
    from .privilege import is_admin
    results.append({"name": "运行权限", "ok": is_admin(),
                    "detail": "管理员（可执行显卡调节）" if is_admin() else "标准权限（调节功能需提权）",
                    "level": "ok" if is_admin() else "warn"})
    return results


def _driver_events(days=7):
    ps = (f"Get-WinEvent -FilterHashtable @{{LogName='System'; StartTime=(Get-Date).AddDays(-{days})}} "
          "-MaxEvents 300 -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Message -match 'nvlddmkm|Display driver|TDR' } | "
          "Select-Object -First 10 | ForEach-Object { "
          "$_.TimeCreated.ToString('MM-dd HH:mm') + ' ' + $_.Id + ' ' + ($_.Message -split \"`n\")[0] }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=60,
                           creationflags=NO_WINDOW, encoding="utf-8", errors="ignore")
        lines = [l.strip() for l in (p.stdout or "").splitlines() if l.strip()]
        return lines
    except Exception:
        return []


def driver_state():
    """驱动状态摘要（供系统工具展示）"""
    idt = hardware.get_identity()
    return {
        "gpu": idt.gpu_name,
        "driver_nv": idt.driver_nv,
        "driver_win": idt.driver_win,
        "inf": idt.driver_inf,
        "smi": tuning.smi_available(),
    }


# ---------------------------------------------------------------- 更新
def check_self_update():
    """软件自更新：读取配置的清单地址（JSON: {version, url, notes}）"""
    url = settings.get_settings().get("update_manifest") or ""
    if not url:
        return None, "未配置更新源（设置中心 → 软件更新源）"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "GALAX-GPU-MASTER"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        from ..version import APP_VERSION
        latest = str(data.get("version") or "")
        from .driver import compare
        if latest and compare(latest, APP_VERSION) > 0:
            return data, f"发现新版本 {latest}"
        return data, f"已是最新版本（{APP_VERSION}）"
    except Exception as e:
        return None, f"检查失败：{e}"