"""显卡调节：全部通过 NVIDIA 官方命令行 nvidia-smi 执行（需要管理员权限）

不写入未公开的 NVAPI 结构体，避免向驱动提交未经验证的数据。
"""
import os
import re
import subprocess

from . import logbook

SMI = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe")
CREATE_NO_WINDOW = 0x08000000

ERROR_HINTS = [
    ("Insufficient Permissions", "权限不足：请以管理员身份运行后再试"),
    ("does not have permission", "权限不足：请以管理员身份运行后再试"),
    ("not supported", "当前显卡或驱动不支持该设置"),
    ("Unknown Error", "驱动拒绝了该设置，请确认数值在允许范围内"),
    ("not found", "未找到 NVIDIA 显卡或 nvidia-smi 不可用"),
    ("Argument", "参数超出允许范围"),
]


def smi_available():
    return os.path.exists(SMI)


def run(args, timeout=25):
    """执行 nvidia-smi，返回 (成功, 输出合并文本)"""
    if not smi_available():
        return False, "未找到 nvidia-smi.exe（NVIDIA 驱动未正确安装）"
    try:
        p = subprocess.run([SMI] + args, capture_output=True, text=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="ignore")
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0, out.strip()
    except subprocess.TimeoutExpired:
        return False, "nvidia-smi 执行超时（驱动可能无响应）"
    except Exception as e:
        return False, f"nvidia-smi 执行失败：{e}"


def explain(text):
    t = text or ""
    for key, hint in ERROR_HINTS:
        if key.lower() in t.lower():
            return hint
    first = t.strip().splitlines()[0] if t.strip() else "未知错误"
    return first


FIELDS = ("power.limit,power.default_limit,power.min_limit,power.max_limit,"
          "clocks.gr,clocks.max.gr,clocks.mem,clocks.max.mem,"
          "temperature.gpu,fan.speed,persistence_mode")


def query():
    ok, out = run([f"--query-gpu={FIELDS}", "--format=csv,noheader,nounits"])
    if not ok:
        return None
    line = out.splitlines()[0] if out else ""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 11:
        return None

    def num(s, cast=float):
        try:
            return cast(s)
        except Exception:
            return None

    return {
        "power_limit": num(parts[0]),
        "power_default": num(parts[1]),
        "power_min": num(parts[2]),
        "power_max": num(parts[3]),
        "clock_core": num(parts[4], int),
        "clock_max": num(parts[5], int),
        "clock_mem": num(parts[6], int),
        "clock_mem_max": num(parts[7], int),
        "temp": num(parts[8]),
        "fan": num(parts[9]),
        "persistence": parts[10],
    }


# ------------------------------------------------------------------ 写入
def set_power_limit(watts):
    ok, out = run(["-i", "0", "-pl", str(int(round(watts)))])
    verify = query()
    verified = None
    if verify and verify.get("power_limit") is not None:
        verified = abs(verify["power_limit"] - watts) <= 1.0
    logbook.event("tune", f"设置功耗上限 {watts:g} W",
                  "info" if ok else "error",
                  f"nvidia-smi 返回：{out[:220]}" + ("" if verified is None else
                                                   f" | 回读校验：{'一致' if verified else '不一致'}"))
    if ok:
        return True, f"功耗上限已设置为 {watts:g} W" + ("（已回读确认）" if verified else "")
    return False, explain(out)


def lock_core_clock(min_mhz, max_mhz):
    ok, out = run(["-i", "0", "-lgc", f"{int(min_mhz)},{int(max_mhz)}"])
    logbook.event("tune", f"锁定核心频率 {min_mhz}–{max_mhz} MHz",
                  "info" if ok else "error", out[:220])
    return (True, f"核心频率已锁定在 {min_mhz}–{max_mhz} MHz") if ok else (False, explain(out))


def reset_core_clock():
    ok, out = run(["-i", "0", "-rgc"])
    logbook.event("tune", "解除核心频率锁定", "info" if ok else "error", out[:200])
    return (True, "核心频率锁定已解除") if ok else (False, explain(out))


def lock_mem_clock(min_mhz, max_mhz):
    ok, out = run(["-i", "0", "-lmc", f"{int(min_mhz)},{int(max_mhz)}"])
    logbook.event("tune", f"锁定显存频率 {min_mhz}–{max_mhz} MHz",
                  "info" if ok else "error", out[:220])
    return (True, f"显存频率已锁定在 {min_mhz}–{max_mhz} MHz") if ok else (False, explain(out))


def reset_mem_clock():
    ok, out = run(["-i", "0", "-rmc"])
    logbook.event("tune", "解除显存频率锁定", "info" if ok else "error", out[:200])
    return (True, "显存频率锁定已解除") if ok else (False, explain(out))


def set_persistence(on=True):
    ok, out = run(["-i", "0", "-pm", "1" if on else "0"])
    return (True, "持久模式已开启") if ok else (False, explain(out))


def restore_defaults():
    """恢复默认：功耗上限回到出厂值，解除所有时钟锁定"""
    msgs = []
    d = query() or {}
    if d.get("power_default"):
        ok, m = set_power_limit(d["power_default"])
        msgs.append("功耗上限 " + m)
    ok1, m1 = reset_core_clock()
    msgs.append(m1)
    ok2, m2 = reset_mem_clock()
    msgs.append(m2)
    logbook.event("tune", "一键恢复默认设置", "info", "；".join(msgs))
    return all([ok1, ok2]), "；".join(msgs)


# ------------------------------------------------------------------ 预设
def preset(name, cap, current=None):
    """三种预设：性能 / 均衡 / 静音（基于真实可调项组合）"""
    d = current or query() or {}
    pmin = d.get("power_min") or cap.power_min
    pmax = d.get("power_max") or cap.power_max
    pdef = d.get("power_default") or cap.power_default
    cmax = d.get("clock_max") or cap.clock_max

    if name == "性能模式":
        return {"power": pmax, "lock": (max(300, int(cmax * 0.9)), int(cmax)), "reset_mem": True}
    if name == "静音模式":
        target = max(pmin, round(pdef * 0.85))
        return {"power": target, "lock": (max(300, int(cmax * 0.55)), int(cmax * 0.7)),
                "reset_mem": True}
    return {"power": pdef, "lock": None, "reset_mem": True}   # 均衡模式


def apply_preset(name, cap, current=None):
    cfg = preset(name, cap, current)
    steps = []
    ok_all = True
    if cfg["power"]:
        ok, m = set_power_limit(cfg["power"])
        steps.append(m)
        ok_all = ok_all and ok
    if cfg["lock"]:
        ok, m = lock_core_clock(*cfg["lock"])
        steps.append(m)
        ok_all = ok_all and ok
    else:
        ok, m = reset_core_clock()
        steps.append(m)
        ok_all = ok_all and ok
    if cfg["reset_mem"]:
        ok, m = reset_mem_clock()
        steps.append(m)
        ok_all = ok_all and ok
    logbook.event("tune", f"应用预设：{name}", "info" if ok_all else "warn", "；".join(steps))
    return ok_all, "；".join(steps), cfg