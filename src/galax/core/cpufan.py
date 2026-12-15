"""GALAX CPU FAN MASTER —— 主板风扇独立控制核心层

真实数据链：
    PawnIO 内核驱动（signed，LHM 官方依赖）
        └─ LibreHardwareMonitorLib (.NET 8)
              └─ SuperIO: Nuvoton NCT6798D (LPC 0x2E/0x2F, HWM base 0x290)
                    ├─ Fan RPM（每个通道独立）
                    ├─ Control 占空比（可写，SetSoftware / SetDefault）
                    └─ 主板温度 1..6
    CPU 温度：AMD Ryzen Tctl/Tdie（LHM 通过 SMU 读取，不是主板传感器）

原则：
    * 只暴露 LHM 真实枚举到 Control + Fan 传感器的通道，其余一律“主板无此接口”。
    * 写入失败 / 读不到数据 → 立刻 SetDefault() 交还 BIOS 自动控制，并上报原因。
    * 任何情况下不改 BIOS、不关闭 CPU 过热保护；CPU 温度超过保护阈值强制 100%。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time

from . import logbook, settings

# ------------------------------------------------------------------ 常量
MODE_AUTO = "auto"
MODE_SILENT = "silent"
MODE_STANDARD = "standard"
MODE_PERFORMANCE = "performance"
MODE_FULL = "full"
MODE_MANUAL = "manual"
MODE_CUSTOM = "custom"

MODES = [MODE_AUTO, MODE_SILENT, MODE_STANDARD, MODE_PERFORMANCE, MODE_FULL, MODE_MANUAL, MODE_CUSTOM]
MODE_LABELS = {
    MODE_AUTO: "AUTO 自动",
    MODE_SILENT: "SILENT 静音",
    MODE_STANDARD: "STANDARD 标准",
    MODE_PERFORMANCE: "PERFORMANCE 性能",
    MODE_FULL: "FULL SPEED 全速",
    MODE_MANUAL: "MANUAL 手动",
    MODE_CUSTOM: "CUSTOM 自定义",
}
MODE_HINT = {
    MODE_AUTO: "交还主板 BIOS 自动控制（SetDefault），软件完全不介入",
    MODE_SILENT: "低转速优先，仅在高温段拉升",
    MODE_STANDARD: "贴近主板默认曲线",
    MODE_PERFORMANCE: "提前提速，温度更低",
    MODE_FULL: "锁定 100% 占空比",
    MODE_MANUAL: "固定占空比，由手动滑块决定",
    MODE_CUSTOM: "使用你自己编辑的曲线（可增删拖动节点）",
}

PRESET_CURVES = {
    MODE_SILENT: [[30, 20], [50, 25], [60, 35], [70, 55], [80, 80], [85, 100], [95, 100]],
    MODE_STANDARD: [[30, 30], [45, 35], [55, 45], [65, 60], [75, 80], [82, 100], [95, 100]],
    MODE_PERFORMANCE: [[30, 45], [40, 55], [50, 70], [60, 85], [70, 100], [95, 100]],
    MODE_FULL: [[30, 100], [95, 100]],
    MODE_MANUAL: [[30, 50], [95, 50]],
}
DEFAULT_CURVE = [[30, 30], [45, 35], [55, 45], [65, 60], [75, 80], [82, 100], [95, 100]]

CPU_GUARD_TEMP = 85.0        # CPU 保护阈值：达到即强制 100%
CPU_GUARD_RELEASE = 78.0     # 回落到该温度以下才解除强制
CPUFAN_POLL = 1.5            # 采样周期（秒）

# 9 个需求接口 → 本机真实 SuperIO 通道（1 基）
CHANNEL_SLOTS = [
    ("cpu1", "CPU FAN 1", "CPU_FAN", 1),
    ("cpu2", "CPU FAN 2", "CPU_FAN2 / CPU_FAN_2", None),
    ("opt", "CPU OPT", "CPU_OPT", None),
    ("sys1", "SYS FAN 1", "CHA_FAN1", 2),
    ("sys2", "SYS FAN 2", "CHA_FAN2", 3),
    ("sys3", "SYS FAN 3", "CHA_FAN3", None),
    ("sys4", "SYS FAN 4", "CHA_FAN4", None),
    ("sys5", "SYS FAN 5", "CHA_FAN5", None),
    ("sys6", "SYS FAN 6", "CHA_FAN6", None),
]

# 已验证主板：品牌/型号 → (slot_key, 真实丝印, SuperIO 通道号)
BOARD_MAPS = {
    ("ASUSTeK COMPUTER INC.", "PRIME B550M-K ARGB"): {
        "cpu1": ("CPU_FAN", 1),
        "sys1": ("CHA_FAN1", 2),
        "sys2": ("CHA_FAN2", 3),
    },
}
BOARD_NOTE = {
    ("ASUSTeK COMPUTER INC.", "PRIME B550M-K ARGB"):
        "华硕 PRIME B550M-K ARGB 板载风扇接口只有 CPU_FAN、CHA_FAN1、CHA_FAN2 三个，"
        "其余 6 个接口本主板不存在，因此不提供任何虚构的转速或调速数据。",
}


def dll_dir():
    """LibreHardwareMonitor 依赖目录"""
    env = os.environ.get("GALAX_CPUFAN_DLL")
    if env and os.path.isdir(env):
        return env
    root = settings.app_root()
    cands = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(os.path.join(meipass, "native", "lhm"))
    cands += [os.path.join(root, "native", "lhm"),
              os.path.join(os.path.dirname(__file__), "..", "native", "lhm")]
    for cand in cands:
        cand = os.path.abspath(cand)
        if os.path.isfile(os.path.join(cand, "LibreHardwareMonitorLib.dll")):
            return cand
    return os.path.abspath(os.path.join(root, "native", "lhm"))


def profiles_dir():
    d = os.path.join(settings.data_dir(), "cpufan_profiles")
    os.makedirs(d, exist_ok=True)
    return d


# ------------------------------------------------------------------ 硬件后端
class HardwareBackend:
    """LibreHardwareMonitor 封装：只读传感器 + 可写 Control"""

    def __init__(self):
        self.ok = False
        self.error = ""
        self.board_vendor = ""
        self.board_model = ""
        self.chip = ""
        self._computer = None
        self._sio = None
        self._lock = threading.RLock()

    # ---------------------------------------------------------- 初始化
    def open(self):
        with self._lock:
            if self.ok:
                return True
            try:
                import pythonnet
                try:
                    pythonnet.load("coreclr")
                except Exception:
                    pass
                import clr as _clr
                d = dll_dir()
                for name in ("System.Management.dll", "HidSharp.dll", "LibreHardwareMonitorLib.dll"):
                    p = os.path.join(d, name)
                    if not os.path.isfile(p):
                        raise RuntimeError(f"缺少依赖文件 {name}（{d}）")
                    _clr.AddReference(p)
                from LibreHardwareMonitor.Hardware import Computer
                comp = Computer()
                comp.IsCpuEnabled = True
                comp.IsMotherboardEnabled = True
                comp.IsControllerEnabled = False
                comp.Open()
                self._computer = comp
                self._locate()
                self.ok = self._sio is not None
                if not self.ok:
                    self.error = ("未枚举到主板 SuperIO 硬件监控芯片：请确认已安装 PawnIO 驱动"
                                  "并以管理员身份运行（普通权限无法访问 LPC 端口）")
                return self.ok
            except Exception as e:
                self.error = f"硬件层初始化失败：{e}"
                logbook.log(self.error, "error")
                self.ok = False
                return False

    def _locate(self):
        for hw in self._computer.Hardware:
            name = str(hw.Name)
            if "Motherboard" in str(hw.HardwareType):
                self.board_model = name
            if str(hw.HardwareType).endswith("Cpu") or "Cpu" in str(hw.HardwareType):
                pass
            for sub in getattr(hw, "SubHardware", []):
                if "Nuvoton" in str(sub.Name) or "ITE" in str(sub.Name) or "Winbond" in str(sub.Name):
                    self._sio = sub
                    self.chip = str(sub.Name)
                    self.board_model = str(hw.Name)
        try:
            self.board_vendor = _wmi_board_vendor()
        except Exception:
            self.board_vendor = ""

    # ---------------------------------------------------------- 读取
    def sample(self):
        """返回 {cpu_temp, cpu_name, temps:{name:value}, channels:{idx:{rpm,duty,control}}}"""
        with self._lock:
            if not self.ok:
                return None
            try:
                for hw in self._computer.Hardware:
                    try:
                        hw.Update()
                    except Exception:
                        pass
                cpu_temp = None
                cpu_name = ""
                for hw in self._computer.Hardware:
                    if "Cpu" not in str(hw.HardwareType):
                        continue
                    cpu_name = str(hw.Name)
                    best = None
                    for s in hw.Sensors:
                        if str(s.SensorType) == "Temperature" and s.Value is not None:
                            nm = str(s.Name)
                            if "Tctl" in nm or "Package" in nm or "Core (Tctl" in nm:
                                cpu_temp = float(s.Value)
                                break
                            if best is None:
                                best = float(s.Value)
                    if cpu_temp is None:
                        cpu_temp = best
                temps = {}
                chans = {}
                if self._sio is not None:
                    self._sio.Update()
                    for s in self._sio.Sensors:
                        st = str(s.SensorType)
                        nm = str(s.Name)
                        if st == "Temperature" and s.Value is not None:
                            temps[nm] = float(s.Value)
                        elif st == "Fan" and s.Value is not None:
                            idx = _idx_of(nm, "Fan #")
                            if idx:
                                chans.setdefault(idx, {})["rpm"] = float(s.Value)
                        elif st == "Control" and s.Value is not None:
                            idx = _idx_of(nm, "Fan #")
                            if idx:
                                chans.setdefault(idx, {})["duty"] = float(s.Value)
                                chans[idx]["control"] = s
                    for idx, d in chans.items():
                        d.setdefault("rpm", 0.0)
                        d.setdefault("duty", 0.0)
                return {"cpu_temp": cpu_temp, "cpu_name": cpu_name,
                        "temps": temps, "channels": chans}
            except Exception as e:
                self.error = f"采样失败：{e}"
                logbook.log(self.error, "error")
                return None

    # ---------------------------------------------------------- 写入
    def set_duty(self, sio_index, pct, sample=None):
        """真实写入占空比；返回 (ok, 错误信息)"""
        with self._lock:
            s = self._control(sio_index, sample)
            if s is None or s.Control is None:
                return False, f"通道 {sio_index} 没有可写 Control 接口"
            try:
                v = max(0.0, min(100.0, float(pct)))
                s.Control.SetSoftware(v)
                return True, ""
            except Exception as e:
                return False, f"写入失败：{e}"

    def restore_default(self, sio_index, sample=None):
        with self._lock:
            s = self._control(sio_index, sample)
            if s is None or s.Control is None:
                return False, f"通道 {sio_index} 没有可写 Control 接口"
            try:
                s.Control.SetDefault()
                return True, ""
            except Exception as e:
                return False, f"恢复默认失败：{e}"

    def _control(self, sio_index, sample=None):
        data = sample if sample is not None else self.sample()
        if not data:
            return None
        d = data["channels"].get(int(sio_index))
        return d.get("control") if d else None

    def close(self):
        with self._lock:
            try:
                if self._computer is not None:
                    self._computer.Close()
            except Exception:
                pass
            self._computer = None
            self._sio = None
            self.ok = False


def _idx_of(name, prefix):
    try:
        return int(name.replace(prefix, "").strip())
    except Exception:
        return None


def _wmi_board_vendor():
    try:
        import subprocess
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_BaseBoard).Manufacturer"],
                             capture_output=True, text=True, timeout=8,
                             creationflags=0x08000000)
        return (out.stdout or "").strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ 通道模型
class Channel:
    def __init__(self, key, label, header, sio_index=None, supported=False, reason=""):
        self.key = key
        self.label = label
        self.header = header
        self.sio_index = sio_index
        self.supported = supported
        self.reason = reason
        self.rpm = 0.0
        self.duty = 0.0
        self.mode = MODE_AUTO
        self.manual_duty = 50
        self.curve = [list(p) for p in DEFAULT_CURVE]
        self.stop_temp = 30.0
        self.start_temp = 36.0
        self.hyst = 3.0
        self.temp_source = "cpu"      # cpu | board
        self.status = "未连接"
        self.fault = ""
        self._last_applied = None
        self._fault_since = None
        self._running = True

    def to_cfg(self):
        return {"mode": self.mode, "manual_duty": self.manual_duty, "curve": self.curve,
                "stop_temp": self.stop_temp, "start_temp": self.start_temp,
                "hyst": self.hyst, "temp_source": self.temp_source}

    def from_cfg(self, d):
        if not isinstance(d, dict):
            return
        self.mode = d.get("mode", self.mode)
        self.manual_duty = int(d.get("manual_duty", self.manual_duty))
        c = d.get("curve")
        if isinstance(c, list) and len(c) >= 2:
            self.curve = [[float(p[0]), float(p[1])] for p in c if len(p) == 2]
        self.stop_temp = float(d.get("stop_temp", self.stop_temp))
        self.start_temp = float(d.get("start_temp", self.start_temp))
        self.hyst = float(d.get("hyst", self.hyst))
        self.temp_source = d.get("temp_source", self.temp_source)


def eval_curve(curve, temp):
    """曲线求值：节点按温度升序，线性插值"""
    pts = sorted(curve, key=lambda p: p[0])
    if not pts:
        return 50.0
    if temp <= pts[0][0]:
        return float(pts[0][1])
    if temp >= pts[-1][0]:
        return float(pts[-1][1])
    for i in range(1, len(pts)):
        t0, v0 = pts[i - 1]
        t1, v1 = pts[i]
        if t0 <= temp <= t1:
            if t1 == t0:
                return float(v1)
            k = (temp - t0) / (t1 - t0)
            return float(v0 + (v1 - v0) * k)
    return float(pts[-1][1])


# ------------------------------------------------------------------ 管理器
class CpuFanManager:
    """独立于 GPU 风扇的管理器，两者共享硬件但互不干扰（GPU 走 NVAPI）"""

    def __init__(self, cfg=None):
        self.cfg = cfg or settings.get_settings()
        self.backend = HardwareBackend()
        self.channels = {}
        self.cpu_temp = None
        self.cpu_name = ""
        self.board_temps = {}
        self.last_error = ""
        self.started = False
        self._th = None
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._guard_active = False
        self._build_channels()
        self._load_cfg()

    # ---------------------------------------------------------- 通道
    def _build_channels(self):
        key = (self.backend.board_vendor, self.backend.board_model)
        for k, label, header, idx in CHANNEL_SLOTS:
            self.channels[k] = Channel(k, label, header, idx)

    def detect(self):
        """打开硬件并按真实枚举结果标记可用通道"""
        ok = self.backend.open()
        model = (self.backend.board_model or "").strip()
        for pre in ("ASUS ", "ASUSTeK ", "ASUSTeK COMPUTER INC. "):
            if model.upper().startswith(pre.upper()):
                model = model[len(pre):].strip()
        bkey = ((self.backend.board_vendor or "").strip(), model)
        board_map = BOARD_MAPS.get(bkey)
        if board_map is None:
            for (v, m), mp in BOARD_MAPS.items():
                if m and m.lower() in model.lower():
                    board_map = mp
                    break
        sample = self.backend.sample() if ok else None
        avail = set((sample or {}).get("channels", {}).keys())
        for k, label, header, idx in CHANNEL_SLOTS:
            ch = self.channels[k]
            ch.sio_index = None
            ch.supported = False
            if board_map is not None:
                if k in board_map:
                    ch.header, ch.sio_index = board_map[k]
                    ch.supported = ch.sio_index in avail
                    ch.reason = "" if ch.supported else "该接口存在，但当前无法访问其传感器"
                else:
                    ch.reason = ("本主板（华硕 PRIME B550M-K ARGB）没有这个风扇接口："
                                 "板载仅有 CPU_FAN、CHA_FAN1、CHA_FAN2 三个 4 针接口")
            else:
                # 未知主板：只暴露真实枚举到 Control 的通道，绝不虚构
                cand = idx if idx in avail else None
                if cand is None:
                    for i in sorted(avail):
                        if i not in [c.sio_index for c in self.channels.values() if c.sio_index]:
                            cand = i
                            break
                if cand is not None:
                    ch.sio_index = cand
                    ch.supported = True
                    ch.header = f"SuperIO 通道 {cand}"
                else:
                    ch.reason = "未在 SuperIO 上枚举到该通道（主板可能没有此接口）"
        if not ok:
            for ch in self.channels.values():
                ch.reason = self.backend.error or "硬件层不可用"
        return ok

    def supported_channels(self):
        return [c for c in self.channels.values() if c.supported]

    # ---------------------------------------------------------- 配置
    def _load_cfg(self):
        data = self.cfg.get("cpufan", {}) or {}
        for k, v in (data.get("channels") or {}).items():
            if k in self.channels:
                self.channels[k].from_cfg(v)
        self.autostart = bool(data.get("autostart", False))

    def save_cfg(self):
        data = {"channels": {k: c.to_cfg() for k, c in self.channels.items()},
                "autostart": bool(getattr(self, "autostart", False))}
        self.cfg.set("cpufan", data)

    # ---------------------------------------------------------- 采样线程
    def start(self):
        if self.started:
            return
        if not self.backend.ok and not self.backend.open():
            self.last_error = self.backend.error
            return
        self.started = True
        self._stop.clear()
        self._th = threading.Thread(target=self._loop, name="cpufan", daemon=True)
        self._th.start()

    def stop(self):
        self._stop.set()
        self.started = False

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as e:
                self.last_error = f"控制循环异常：{e}"
                logbook.log(self.last_error, "error")
                self.restore_all()
            self._stop.wait(CPUFAN_POLL)

    # ---------------------------------------------------------- 核心控制
    def tick(self):
        data = self.backend.sample()
        if not data:
            self.last_error = self.backend.error or "读取不到传感器数据"
            return
        with self._lock:
            self.cpu_temp = data.get("cpu_temp")
            self.cpu_name = data.get("cpu_name", "")
            self.board_temps = data.get("temps", {})
            guard = self.cpu_temp is not None and self.cpu_temp >= CPU_GUARD_TEMP
            if guard and not self._guard_active:
                self._guard_active = True
                logbook.event("cpufan", f"CPU 温度 {self.cpu_temp:.1f}℃ ≥ {CPU_GUARD_TEMP}，强制全速散热")
            elif self._guard_active and (self.cpu_temp is None or self.cpu_temp < CPU_GUARD_RELEASE):
                self._guard_active = False

            for ch in self.channels.values():
                if not ch.supported:
                    continue
                d = data["channels"].get(ch.sio_index) or {}
                ch.rpm = float(d.get("rpm") or 0.0)
                ch.duty = float(d.get("duty") or 0.0)
                self._apply(ch, guard)

    def temp_for(self, ch):
        if ch.temp_source == "board":
            vals = [v for k, v in self.board_temps.items()]
            if vals:
                return max(vals)
            return None
        return self.cpu_temp

    def _apply(self, ch, guard=False):
        if guard:
            self._write(ch, 100.0, "CPU 过热保护：强制 100%")
            return
        mode = ch.mode
        if mode == MODE_AUTO:
            if ch._last_applied != "auto":
                self.backend.restore_default(ch.sio_index)
                ch._last_applied = "auto"
            ch.status = "主板自动控制"
            return

        if mode == MODE_FULL:
            target = 100.0
        elif mode == MODE_MANUAL:
            target = float(ch.manual_duty)
        else:
            curve = PRESET_CURVES.get(mode, ch.curve)
            temp = self.temp_for(ch)
            if temp is None:
                ch.status = "等待温度数据"
                return
            # 启停温度 + 温度滞后
            if temp >= ch.start_temp:
                ch._running = True
            elif temp <= ch.stop_temp:
                ch._running = False
            if getattr(ch, "_running", True) is False:
                self._write(ch, 0.0, f"{temp:.0f}℃ ≤ 停转温度 {ch.stop_temp:.0f}℃，停转")
                return
            target = eval_curve(curve, temp)
            # 滞后：温度回落不足 hyst 时不降低占空比
            if ch._last_applied not in (None, "auto") and isinstance(ch._last_applied, (int, float)):
                if target < ch._last_applied and (ch.start_temp <= temp) and \
                        temp > ch.stop_temp and (ch._last_applied - target) < ch.hyst:
                    target = ch._last_applied
        self._write(ch, target, "")

    def _write(self, ch, target, note):
        target = max(0.0, min(100.0, round(float(target))))
        if ch._last_applied == target:
            if not note:
                ch.status = f"运行中 {target:.0f}%"
            else:
                ch.status = note
            return
        ok, err = self.backend.set_duty(ch.sio_index, target)
        if ok:
            ch._last_applied = target
            ch.duty = target
            ch.status = note or f"运行中 {target:.0f}%"
            ch.fault = ""
        else:
            ch.fault = err
            ch.status = "写入失败，已交还主板"
            self.backend.restore_default(ch.sio_index)
            ch._last_applied = "auto"
            self.last_error = err
            logbook.log(f"{ch.label} {err}", "error")

    def set_mode(self, key, mode):
        ch = self.channels.get(key)
        if not ch:
            return
        ch.mode = mode
        ch._last_applied = None
        ch._running = True
        if mode in PRESET_CURVES and mode != MODE_CUSTOM and mode != MODE_MANUAL:
            ch.curve = [list(p) for p in PRESET_CURVES[mode]]
        self.save_cfg()

    def set_manual(self, key, pct):
        ch = self.channels.get(key)
        if not ch:
            return
        ch.manual_duty = int(max(0, min(100, pct)))
        ch.mode = MODE_MANUAL
        ch._last_applied = None
        self.save_cfg()

    def restore_all(self):
        for ch in self.channels.values():
            if ch.supported:
                try:
                    self.backend.restore_default(ch.sio_index)
                except Exception:
                    pass
                ch._last_applied = "auto"
                ch.mode = MODE_AUTO
                ch.status = "已交还主板自动控制"
        self.save_cfg()

    # ---------------------------------------------------------- 方案导入导出
    def export_profile(self, path):
        data = {"app": "GALAX CPU FAN MASTER", "version": 1,
                "board": f"{self.backend.board_vendor} {self.backend.board_model}",
                "chip": self.backend.chip,
                "channels": {k: c.to_cfg() for k, c in self.channels.items()}}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def import_profile(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        chans = data.get("channels") or {}
        n = 0
        for k, v in chans.items():
            if k in self.channels:
                self.channels[k].from_cfg(v)
                self.channels[k]._last_applied = None
                n += 1
        self.save_cfg()
        return n


_manager = None


def manager():
    global _manager
    if _manager is None:
        _manager = CpuFanManager()
    return _manager