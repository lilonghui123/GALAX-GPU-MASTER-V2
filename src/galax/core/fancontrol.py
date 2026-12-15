"""真实风扇控制：NVML 官方接口（SetFanSpeed_v2 / SetFanControlPolicy / SetDefaultFanSpeed_v2）

本机实测（RTX 5060 / 驱动 621.01 / 管理员）：
  nvmlDeviceSetFanControlPolicy(fan, MANUAL) -> 0
  nvmlDeviceSetFanSpeed_v2(fan, 60)          -> 0，回读占空比随动
  nvmlDeviceSetDefaultFanSpeed_v2(fan)       -> 0，恢复驱动自动
非管理员时以上接口返回 4（NO_PERMISSION），因此写入必须提权。
"""
import json
import os
import threading
import time

from . import logbook, nvml_api, settings

POLICY_AUTO = 0          # 温度连续控制（驱动自动）
POLICY_MANUAL = 1

MODE_AUTO = "auto"
MODE_ULTRA = "ultra"
MODE_SILENT = "silent"
MODE_PERFORMANCE = "performance"
MODE_MAX = "max"
MODE_MANUAL = "manual"
MODE_CUSTOM = "custom"
MODE_ZERO = "zero"

MODES = [MODE_AUTO, MODE_ULTRA, MODE_SILENT, MODE_PERFORMANCE, MODE_MAX,
         MODE_MANUAL, MODE_CUSTOM, MODE_ZERO]

MODE_LABELS = {
    MODE_AUTO: "自动模式",
    MODE_ULTRA: "极致静音",
    MODE_SILENT: "静音模式",
    MODE_PERFORMANCE: "性能模式",
    MODE_MAX: "全速模式",
    MODE_MANUAL: "手动模式",
    MODE_CUSTOM: "自定义曲线",
    MODE_ZERO: "零转速模式",
}

# 用户给定的参考曲线（可编辑，运行时按型号上限裁剪）
DEFAULT_CURVE = [[30, 0], [40, 20], [50, 30], [60, 45], [65, 55],
                 [70, 65], [75, 80], [80, 90], [85, 100]]

PRESET_CURVES = {
    # 极致静音：实测该卡占空比硬下限 30%（写入 26/22/18/12/0 全部回读 30），
    # 因此 30% 一路压到 74℃，把升速全部推到 76℃ 之后，≥80℃ 直接 100% 兜底
    MODE_ULTRA: [[30, 30], [70, 30], [73, 34], [76, 42], [78, 58], [79, 80], [80, 100], [85, 100]],
    MODE_SILENT: [[45, 18], [55, 25], [65, 38], [72, 50], [78, 62], [84, 80], [88, 95]],
    MODE_PERFORMANCE: [[38, 45], [48, 58], [58, 70], [68, 82], [76, 90], [84, 100]],
}

# 极致静音的硬性温度上限：达到即 100%，不受“过温保护阈值”设置影响
ULTRA_LIMIT = 80
# 极致静音的低温停转区间：≤ STOP 交还驱动（VBIOS 0 RPM），≥ START 收回手动
ULTRA_STOP = 48
ULTRA_START = 56

RC_TEXT = {
    0: "成功",
    3: "显卡/驱动不支持",
    4: "权限不足（需要管理员）",
    25: "驱动未提供该接口",
}


def rc_text(rc):
    return RC_TEXT.get(rc, f"错误码 {rc}")


def _log(msg, level="info"):
    """同时写运行日志与事件日志（事件中心可按“fan”分类筛选）"""
    try:
        logbook.log(msg, level)
    except Exception:
        pass
    try:
        logbook.event("fan", msg, level)
    except Exception:
        pass


def eval_curve(curve, temp):
    """按温度线性插值求转速；curve 为 [[temp, pct], ...] 升序"""
    if not curve:
        return 0
    pts = sorted(([float(t), float(p)] for t, p in curve), key=lambda x: x[0])
    if temp <= pts[0][0]:
        return int(round(pts[0][1]))
    if temp >= pts[-1][0]:
        return int(round(pts[-1][1]))
    for i in range(len(pts) - 1):
        t0, p0 = pts[i]
        t1, p1 = pts[i + 1]
        if t0 <= temp <= t1:
            if t1 == t0:
                return int(round(p1))
            k = (temp - t0) / (t1 - t0)
            return int(round(p0 + (p1 - p0) * k))
    return int(round(pts[-1][1]))


class FanController:
    """NVML 风扇写入通道"""

    def __init__(self):
        self.nv = nvml_api.get_nvml()
        self._h = None
        self._lib = None
        self._fans = 0
        self._bound = False
        self.last_error = None
        if self.nv.ready:
            try:
                self._h = self.nv.handle(0)
                self._lib = self.nv.lib
                self._bind()
            except Exception as e:
                self.last_error = str(e)

    def _bind(self):
        L = self._lib
        for name in ("nvmlDeviceSetFanSpeed_v2", "nvmlDeviceSetFanControlPolicy",
                     "nvmlDeviceSetDefaultFanSpeed_v2", "nvmlDeviceGetFanSpeed_v2",
                     "nvmlDeviceGetFanControlPolicy_v2", "nvmlDeviceGetNumFans"):
            fn = getattr(L, name, None)
            if fn is not None:
                fn.restype = __import__("ctypes").c_int
        self._bound = True

    # ---------------------------------------------------------------- 读取
    def available(self):
        return bool(self._bound and self._h and hasattr(self._lib, "nvmlDeviceSetFanSpeed_v2"))

    def fan_count(self):
        import ctypes
        if not self.available():
            return 0
        n = ctypes.c_uint()
        rc = self._lib.nvmlDeviceGetNumFans(self._h, ctypes.byref(n))
        return n.value if rc == 0 else 0

    def duty(self, fan=0):
        import ctypes
        if not self.available():
            return None
        v = ctypes.c_uint()
        rc = self._lib.nvmlDeviceGetFanSpeed_v2(self._h, fan, ctypes.byref(v))
        return v.value if rc == 0 else None

    def policy(self, fan=0):
        import ctypes
        fn = getattr(self._lib, "nvmlDeviceGetFanControlPolicy_v2", None) if self._lib else None
        if fn is None:
            return None
        v = ctypes.c_uint()
        rc = fn(self._h, fan, ctypes.byref(v))
        return v.value if rc == 0 else None

    # ---------------------------------------------------------------- 写入
    def set_policy(self, fan, policy):
        if not self.available():
            return 25
        return self._lib.nvmlDeviceSetFanControlPolicy(self._h, fan, policy)

    def set_speed(self, fan, pct):
        if not self.available():
            return 25
        pct = max(0, min(100, int(pct)))
        return self._lib.nvmlDeviceSetFanSpeed_v2(self._h, fan, pct)

    def set_default(self, fan):
        fn = getattr(self._lib, "nvmlDeviceSetDefaultFanSpeed_v2", None) if self._lib else None
        if fn is None:
            return 25
        return fn(self._h, fan)

    def restore_auto(self):
        """恢复显卡原厂自动控制（policy=AUTO + 驱动默认曲线）"""
        ok = True
        for f in range(max(1, self.fan_count())):
            rc1 = self.set_policy(f, POLICY_AUTO)
            rc2 = self.set_default(f)
            if rc1 not in (0, None) or rc2 not in (0, None):
                ok = False
                self.last_error = f"fan{f}: policy={rc_text(rc1)}, default={rc_text(rc2)}"
        return ok

    # ---------------------------------------------------------------- 能力
    def capability(self):
        """真实判断能否写入：管理员 + 驱动接受（用“写入当前策略”验证，不改转速）"""
        info = {"fans": 0, "writable": False, "reason": "", "duties": [],
                "policies": [], "rpm": None, "rpm_reason": ""}
        if not self.nv.ready:
            info["reason"] = self.nv.error or "NVML 不可用"
            return info
        info["fans"] = self.fan_count() or 1
        for f in range(info["fans"]):
            info["duties"].append(self.duty(f))
            info["policies"].append(self.policy(f))

        rpm = self.nv.snapshot(0).get("fan_rpm") if self.nv.ready else None
        info["rpm"] = rpm
        info["rpm_reason"] = "" if rpm is not None else \
            "nvmlDeviceGetFanSpeedRPM 返回 25（该卡不提供 RPM 传感器，仅提供占空比）"

        if not self.available():
            info["reason"] = "NVML 未提供风扇写入接口（nvmlDeviceSetFanSpeed_v2 缺失）"
            return info
        # 标准权限下先把结论定死：驱动对风扇写入一律返回 NO_PERMISSION，
        # 不能再拿“把当前策略写回去”的探测结果当可写（那一步在不少驱动上会返回 0，属误判）。
        try:
            from .privilege import is_admin
            if not is_admin():
                info["reason"] = "需要管理员权限：标准权限下驱动以 NO_PERMISSION 拒绝风扇写入"
                return info
        except Exception:
            pass
        probe_rc = self.set_policy(0, self.policy(0) or POLICY_AUTO)
        if probe_rc == 0:
            info["writable"] = True
            info["reason"] = "NVML 风扇写入通道可用（policy + 占空比）"
        elif probe_rc == 4:
            info["reason"] = "需要管理员权限：驱动以 NO_PERMISSION 拒绝风扇写入"
        else:
            info["reason"] = f"驱动拒绝风扇写入：{rc_text(probe_rc)}"
        return info

    def probe_zero_rpm(self):
        """实测零转速是否被硬件接受（0% 写入 + 2 秒回读 + 立即恢复）"""
        if not self.available():
            return False, "NVML 风扇写入接口不可用"
        f = 0
        rc = self.set_policy(f, POLICY_MANUAL)
        if rc != 0:
            return False, f"策略写入失败：{rc_text(rc)}"
        rc = self.set_speed(f, 0)
        if rc != 0:
            self.restore_auto()
            return False, f"0% 写入被拒绝：{rc_text(rc)}"
        time.sleep(2.0)
        d = self.duty(f)
        self.restore_auto()
        if d is not None and d <= 5:
            return True, f"0% 被接受，回读占空比 {d}%（已恢复自动）"
        return False, f"0% 写入后回读 {d}%，硬件未真正停转（已恢复自动）"


_controller = None


def get_controller():
    global _controller
    if _controller is None:
        _controller = FanController()
    return _controller


class FanManager:
    """风扇策略引擎：模式 → 目标转速 → 真实写入（带滞回/间隔/过温保护）"""

    def __init__(self):
        self.ctl = get_controller()
        self.lock = threading.RLock()
        self.listeners = []
        self.error = ""
        self.last_action = ""
        self.applied = {}          # fan -> 已写入的百分比
        self.last_write = 0.0
        self.last_target = {}
        self.mode = MODE_AUTO
        self.manual = 50
        self.curve = [list(p) for p in DEFAULT_CURVE]
        self.hysteresis = 3
        self.interval = 2.0
        self.start_temp = 50
        self.stop_temp = 38
        self.boost_temp = 85
        self.load_boost = True
        self.zero_supported = False
        self.zero_probe = ""
        self.independent = False
        self.per_fan = {}          # fan -> 手动百分比（独立控制时用）
        self.autoload = False
        self.fan_count = 0
        self.temp = None
        self.load = None
        self._writable = None
        self._writable_at = 0.0
        self._ultra_manual = False      # 极致静音：False=已交还驱动（停转），True=手动接管
        self._load_config()

    # ---------------------------------------------------------------- 配置
    def _load_config(self):
        s = settings.get_settings()
        cfg = s.get("fan") or {}
        if isinstance(cfg, dict):
            self.mode = cfg.get("mode", MODE_AUTO)
            self.manual = int(cfg.get("manual", 50))
            curve = cfg.get("curve")
            if isinstance(curve, list) and len(curve) >= 2:
                self.curve = [[int(p[0]), int(p[1])] for p in curve if len(p) == 2]
            self.hysteresis = int(cfg.get("hysteresis", 3))
            self.interval = float(cfg.get("interval", 2.0))
            self.start_temp = int(cfg.get("start_temp", 50))
            self.stop_temp = int(cfg.get("stop_temp", 38))
            self.boost_temp = int(cfg.get("boost_temp", 85))
            self.load_boost = bool(cfg.get("load_boost", True))
            self.zero_supported = bool(cfg.get("zero_supported", False))
            self.independent = bool(cfg.get("independent", False))
            self.per_fan = {int(k): int(v) for k, v in (cfg.get("per_fan") or {}).items()}
            self.autoload = bool(cfg.get("autoload", False))
        self.fan_count = self.ctl.fan_count() or 1

    def save_config(self, **extra):
        cfg = {
            "mode": self.mode, "manual": self.manual, "curve": self.curve,
            "hysteresis": self.hysteresis, "interval": self.interval,
            "start_temp": self.start_temp, "stop_temp": self.stop_temp,
            "boost_temp": self.boost_temp, "load_boost": self.load_boost,
            "zero_supported": self.zero_supported, "independent": self.independent,
            "per_fan": {str(k): v for k, v in self.per_fan.items()},
            "autoload": self.autoload,
        }
        cfg.update(extra)
        settings.get_settings().set("fan", cfg)

    # ---------------------------------------------------------------- 通知
    def subscribe(self, fn):
        if fn not in self.listeners:
            self.listeners.append(fn)

    def writable(self):
        """能否真正写风扇（带 15 秒缓存，避免每秒都去探测驱动）"""
        import time as _t
        now = _t.time()
        if self._writable is None or now - self._writable_at > 15:
            try:
                self._writable = bool(self.ctl.capability().get("writable"))
            except Exception:
                self._writable = False
            self._writable_at = now
        return self._writable

    def _notify(self):
        for fn in list(self.listeners):
            try:
                fn(self)
            except Exception:
                pass

    def protect_temp(self):
        """当前模式下的过温保护阈值（极致静音固定 80℃ 硬限）"""
        if self.mode == MODE_ULTRA:
            return ULTRA_LIMIT
        return self.boost_temp

    # ---------------------------------------------------------------- 模式
    def target_for(self, temp, load=None, fan=0):
        """按当前模式计算目标转速（0-100）"""
        if temp is None:
            return None
        m = self.mode
        if m == MODE_MAX:
            return 100
        if m == MODE_MANUAL:
            if self.independent:
                return int(self.per_fan.get(fan, self.manual))
            return int(self.manual)
        if m == MODE_ULTRA:
            return eval_curve(PRESET_CURVES[MODE_ULTRA], temp)
        if m == MODE_SILENT:
            return eval_curve(PRESET_CURVES[MODE_SILENT], temp)
        if m == MODE_PERFORMANCE:
            p = eval_curve(PRESET_CURVES[MODE_PERFORMANCE], temp)
            if self.load_boost and load is not None and load >= 85:
                p = max(p, min(100, p + 8))
            return p
        if m == MODE_CUSTOM:
            return eval_curve(self.curve, temp)
        if m == MODE_ZERO:
            if temp <= self.stop_temp:
                return 0
            if temp < self.start_temp:
                # 停转区与启动区之间：保持上次转速或按曲线，避免频繁启停
                return self.applied.get(fan, int(self.curve[0][1]))
            return max(eval_curve(self.curve, temp), 20)
        return None   # auto：交给驱动

    def set_mode(self, mode, persist=True):
        if mode not in MODES:
            return False, "未知模式"
        with self.lock:
            self._writable = None            # 模式切换时重新探测，避免缓存误导
            if mode == MODE_ZERO and not self.zero_supported:
                return False, "零转速需要先通过硬件检测（当前未开通）"
            old = self.mode
            self.mode = mode
            self.error = ""
            self.applied.clear()
            self.last_target.clear()
            self._ultra_manual = False       # 极致静音每次进入都先按“低温停转”状态判定
            if mode == MODE_AUTO:
                ok = self.ctl.restore_auto()
                self.last_action = "恢复驱动自动调速" if ok else f"恢复失败：{self.ctl.last_error}"
                if persist:
                    self.save_config()
                _log(f"风扇模式 → 自动（{self.last_action}）", "fan" if ok else "warning")
                self._notify()
                return ok, self.last_action
            info = self.ctl.capability()
            if not info["writable"]:
                self.mode = old
                self.error = info["reason"]
                self._notify()
                return False, info["reason"]
            if persist:
                self.save_config()
            _log(f"风扇模式 → {MODE_LABELS[mode]}", "fan")
            self._notify()
            return True, MODE_LABELS[mode]

    # ---------------------------------------------------------------- 采样
    def on_sample(self, s):
        """由监控采样回调驱动（主线程），按需写入硬件"""
        if not s:
            return
        self.temp = s.get("temp")
        self.load = s.get("gpu_util")
        if self.mode == MODE_AUTO:
            return
        # 标准权限下驱动一律拒绝写入：不要每秒重试刷错误，直接保持驱动自动调速
        if not self.writable():
            return
        self.fan_count = max(1, self.ctl.fan_count() or self.fan_count)
        temp = self.temp
        if temp is None:
            return
        load = self.load

        # 极致静音的低温停转：手动占空比的下限被固件锁在 30%，
        # 但交还驱动自动后 VBIOS 的零风扇功能会让风扇真正停转（实测 38℃ 时 0%）。
        # 因此低温段用「交还驱动」实现 0 RPM，高温段再收回手动按曲线跑。
        if self.mode == MODE_ULTRA:
            if not self._ultra_manual:
                if temp >= ULTRA_START:
                    self._ultra_manual = True
                    self.applied.clear()
                    _log(f"极致静音：{temp}℃ ≥ {ULTRA_START}℃，收回风扇控制按曲线运行", "fan")
                else:
                    if self.ctl.policy(0) == POLICY_MANUAL:
                        self.ctl.restore_auto()
                        self.applied.clear()
                        self.last_action = "低温停转（交还驱动，0 RPM）"
                        _log(f"极致静音：{temp}℃ ≤ {ULTRA_STOP}℃，交还驱动自动，风扇停转", "fan")
                        self._notify()
                    return
            elif temp <= ULTRA_STOP:
                self._ultra_manual = False
                self.ctl.restore_auto()
                self.applied.clear()
                self.last_action = "低温停转（交还驱动，0 RPM）"
                _log(f"极致静音：{temp}℃ ≤ {ULTRA_STOP}℃，交还驱动自动，风扇停转", "fan")
                self._notify()
                return

        # 过温保护：任何手动模式都必须让位给散热
        protect = temp >= self.protect_temp()
        if protect:
            targets = {f: 100 for f in range(self.fan_count)}
        else:
            targets = {}
            for f in range(self.fan_count):
                t = self.target_for(temp, load, f)
                if t is not None:
                    # 负载过高时统一加码（任何手动模式都不许让显卡过热）
                    if (load is not None and load >= 90
                            and self.mode not in (MODE_AUTO, MODE_ULTRA)):
                        t = min(100, t + 10)
                    targets[f] = t
        if not targets:
            return

        now = time.time()
        if now - self.last_write < self.interval:
            return

        for f, tgt in targets.items():
            tgt = max(0, min(100, int(tgt)))
            cur = self.applied.get(f)
            if cur is not None and abs(tgt - cur) < self.hysteresis and not protect:
                continue
            if self.ctl.policy(f) != POLICY_MANUAL:
                rc = self.ctl.set_policy(f, POLICY_MANUAL)
                if rc not in (0, None):
                    self._fail(f"fan{f} 切换手动策略失败：{rc_text(rc)}")
                    return
            rc = self.ctl.set_speed(f, tgt)
            if rc not in (0, None):
                self._fail(f"fan{f} 写入 {tgt}% 失败：{rc_text(rc)}")
                return
            self.applied[f] = tgt
            self.last_target[f] = tgt
        self.last_write = now
        self.last_action = f"{MODE_LABELS[self.mode]} · 目标 {sorted(set(targets.values()))}%"
        if protect:
            self.last_action = "过温保护 · 风扇 100%"
            _log(f"风扇过温保护触发（{temp} °C ≥ {self.protect_temp()} °C），强制 100%", "warning")
        self._notify()

    def force_apply(self):
        """立即按当前模式写一次（忽略间隔），用于滑块/模式切换后的即时响应"""
        s = {"temp": self.temp, "gpu_util": self.load}
        if s["temp"] is None:
            try:
                snap = nvml_api.get_nvml().snapshot(0)
                s["temp"] = snap.get("temp")
                s["gpu_util"] = snap.get("gpu_util")
            except Exception:
                return
        self.last_write = 0
        self.on_sample(s)

    def _fail(self, msg):
        """写入失败：立即恢复自动控制，避免风扇卡在异常状态"""
        self.error = msg
        _log(f"风扇控制失败：{msg}；已恢复驱动自动控制", "error")
        self.mode = MODE_AUTO
        self.applied.clear()
        self.ctl.restore_auto()
        self.save_config()
        self._notify()

    # ---------------------------------------------------------------- 方案
    def profiles_dir(self):
        d = os.path.join(settings.data_dir(), "fan_profiles")
        os.makedirs(d, exist_ok=True)
        return d

    def list_profiles(self):
        d = self.profiles_dir()
        out = []
        for name in sorted(os.listdir(d)):
            if name.endswith(".json"):
                out.append(name[:-5])
        return out

    def save_profile(self, name):
        name = (name or "").strip()
        if not name:
            return False, "请输入方案名称"
        data = {"mode": self.mode, "manual": self.manual, "curve": self.curve,
                "start_temp": self.start_temp, "stop_temp": self.stop_temp,
                "boost_temp": self.boost_temp, "hysteresis": self.hysteresis,
                "interval": self.interval, "independent": self.independent,
                "per_fan": {str(k): v for k, v in self.per_fan.items()},
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        path = os.path.join(self.profiles_dir(), f"{name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        _log(f"保存风扇方案：{name}", "fan")
        return True, path

    def load_profile(self, name):
        path = os.path.join(self.profiles_dir(), f"{name}.json")
        if not os.path.exists(path):
            return False, "方案不存在"
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        self.manual = int(d.get("manual", self.manual))
        self.curve = [[int(p[0]), int(p[1])] for p in d.get("curve", self.curve)]
        self.start_temp = int(d.get("start_temp", self.start_temp))
        self.stop_temp = int(d.get("stop_temp", self.stop_temp))
        self.boost_temp = int(d.get("boost_temp", self.boost_temp))
        self.hysteresis = int(d.get("hysteresis", self.hysteresis))
        self.interval = float(d.get("interval", self.interval))
        self.independent = bool(d.get("independent", self.independent))
        self.per_fan = {int(k): int(v) for k, v in (d.get("per_fan") or {}).items()}
        ok, msg = self.set_mode(d.get("mode", self.mode))
        self.save_config()
        _log(f"加载风扇方案：{name}", "fan")
        return ok, msg

    def delete_profile(self, name):
        path = os.path.join(self.profiles_dir(), f"{name}.json")
        if os.path.exists(path):
            os.remove(path)
            return True, "已删除"
        return False, "方案不存在"

    def restore_factory(self):
        ok = self.ctl.restore_auto()
        self.mode = MODE_AUTO
        self.zero_supported = False
        self.applied.clear()
        self.save_config()
        _log("恢复原厂风扇控制", "fan" if ok else "warning")
        self._notify()
        return ok, "已恢复原厂自动控制" if ok else f"恢复失败：{self.ctl.last_error}"


_manager = None


def get_manager():
    global _manager
    if _manager is None:
        _manager = FanManager()
    return _manager


def apply_saved_at_startup():
    """开机/启动时按配置自动加载（需要保存时勾选“开机自动加载”）"""
    m = get_manager()
    if not m.autoload or m.mode == MODE_AUTO:
        return None
    info = m.ctl.capability()
    if not info["writable"]:
        _log(f"启动自动加载风扇配置跳过：{info['reason']}", "info")
        return None
    ok, msg = m.set_mode(m.mode)
    _log(f"启动自动加载风扇配置：{msg}", "fan" if ok else "warning")
    return ok, msg