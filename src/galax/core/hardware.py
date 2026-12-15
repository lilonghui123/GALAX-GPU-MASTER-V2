"""硬件识别与能力探测：影驰卡识别、驱动信息、显存规格、可调项能力"""
import os
import re
import winreg

from . import nvapi, nvml_api

GALAX_SUBSYS_VENDOR = "1B4C"   # Galaxy Microsystems（影驰 / KFA2）
NVIDIA_VENDOR = "10DE"

DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def _filetime_to_date(v):
    try:
        v = int(v)
        if v <= 0:
            return None
        import datetime
        return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=v / 10)).strftime("%Y-%m-%d")
    except Exception:
        return None


def read_driver_registry():
    """从显示适配器类键读取驱动版本 / 日期 / INF / 提供商"""
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS) as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        def g(name):
                            try:
                                return winreg.QueryValueEx(k, name)[0]
                            except OSError:
                                return None
                        desc = g("DriverDesc") or ""
                        provider = g("ProviderName") or ""
                        if "NVIDIA" not in provider and "NVIDIA" not in desc:
                            continue
                        out = {
                            "desc": desc,
                            "provider": provider,
                            "version": g("DriverVersion"),
                            "date": _filetime_to_date(g("DriverDate")),
                            "inf": g("InfPath"),
                            "inf_section": g("InfSection"),
                            "key": sub,
                            "matching_id": g("MatchingDeviceId"),
                            "service": g("InstalledDisplayDrivers"),
                        }
                        if out["version"]:
                            return out
                except OSError:
                    continue
    except OSError:
        pass
    return out


def _parse_wmi_date(v):
    """CIM 的 /Date(1792…)/ 与 '2026-10-19' 两种格式都能解析"""
    if not v:
        return None
    s = str(v)
    m = re.search(r"Date\((-?\d+)", s)
    if m:
        try:
            import datetime
            ms = int(m.group(1))
            return (datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=ms)).strftime("%Y-%m-%d")
        except Exception:
            return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    return s[:10] if m else None


def wmi_video_controllers(cache_key=None):
    """通过 CIM 读取显示适配器（用于识别影驰 SUBSYS 与驱动日期）

    每次拉起 PowerShell + CIM 查询约 0.5 秒，是启动里最重的单项之一；
    结果按“显卡型号 + 驱动版本”做签名缓存，驱动没换过就直接读缓存。
    """
    cache_path = None
    if cache_key:
        try:
            from . import settings as settings_mod
            cache_path = os.path.join(settings_mod.data_dir(), "wmi_gpu_cache.json")
        except Exception:
            cache_path = None
    if cache_path:
        try:
            import json
            with open(cache_path, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached.get("key") == cache_key and cached.get("items"):
                return cached["items"]
        except Exception:
            pass
    out = _wmi_query_controllers()
    if cache_path and out:
        try:
            import json
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump({"key": cache_key, "items": out}, f, ensure_ascii=False)
        except Exception:
            pass
    return out


def _wmi_query_controllers():
    """实际执行 CIM 查询（慢路径）"""
    out = []
    try:
        import subprocess
        ps = ("Get-CimInstance Win32_VideoController | "
              "Select-Object Name,DriverVersion,DriverDate,PNPDeviceID,AdapterRAM,VideoProcessor | "
              "ConvertTo-Json -Compress")
        raw = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=20,
                             creationflags=0x08000000).stdout.strip()
        if not raw:
            return out
        import json
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        for d in data:
            pnp = (d.get("PNPDeviceID") or "").upper()
            item = {
                "name": d.get("Name") or "",
                "driver_version": d.get("DriverVersion"),
                "driver_date": _parse_wmi_date(d.get("DriverDate")),
                "pnp": pnp,
                "is_nvidia": "VEN_10DE" in pnp or "NVIDIA" in (d.get("Name") or "").upper(),
                "subsys": None,
                "subsys_vendor": None,
            }
            m = re.search(r"SUBSYS_([0-9A-F]{8})", pnp)
            if m:
                item["subsys"] = m.group(1)
                item["subsys_vendor"] = m.group(1)[4:8]
            out.append(item)
    except Exception:
        pass
    return out


_MEM_TYPES = [
    (r"RTX\s*50\d0", "GDDR7"),
    (r"RTX\s*(4090|4080|4070\s*Ti|4070\s*SUPER|4070)", "GDDR6X"),
    (r"RTX\s*(4060)", "GDDR6"),
    (r"RTX\s*(3090|3080|3070)", "GDDR6X"),
    (r"RTX\s*(3060)", "GDDR6"),
    (r"RTX\s*20\d0", "GDDR6"),
    (r"GTX\s*16\d0", "GDDR6"),
    (r"GTX\s*10(80|70\s*Ti)", "GDDR5X"),
    (r"GTX\s*10\d0", "GDDR5"),
]


def memory_type(name):
    n = (name or "").upper()
    for pat, t in _MEM_TYPES:
        if re.search(pat, n):
            return t
    return None


def serial_from_pnp(pnp):
    return (pnp or "").split("\\")[-1] if pnp else None


class Identity:
    """一次性的静态硬件信息"""

    def __init__(self):
        self.nvml = nvml_api.get_nvml()
        self.nvapi = nvapi.get_nvapi()
        self.sample0 = self.nvml.snapshot(0) if self.nvml.ready else None
        self.driver_reg = read_driver_registry()
        sig = f"{(self.sample0 or {}).get('name')}|{(self.sample0 or {}).get('driver')}|" \
              f"{(self.sample0 or {}).get('pci_id')}"
        self.controllers = wmi_video_controllers(sig)
        self._build()

    def _build(self):
        s = self.sample0 or {}
        name = s.get("name") or "未检测到 NVIDIA 显卡"
        self.gpu_name = name
        ctrl = next((c for c in self.controllers if c["is_nvidia"]), {})
        self.ctrl = ctrl
        self.pnp = ctrl.get("pnp") or ""
        self.subsys = ctrl.get("subsys")
        self.subsys_vendor = ctrl.get("subsys_vendor")
        self.is_galax = (self.subsys_vendor or "").upper() == GALAX_SUBSYS_VENDOR
        self.vendor_label = "影驰 GALAX" if self.is_galax else None
        self.pci_id = s.get("pci_id")
        self.device_id = self.pci_id[0:4] if self.pci_id and len(self.pci_id) >= 8 else None

        self.vram_mb = s.get("mem_total")
        self.vram_type = memory_type(name)
        self.bus_width = s.get("mem_bus")
        clk_mem = s.get("clock_mem_max") or s.get("clock_mem")
        self.bandwidth = (round(clk_mem * 2 * self.bus_width / 8 / 1000, 1)
                          if clk_mem and self.bus_width else None)

        self.driver_nv = s.get("driver")
        self.driver_win = ctrl.get("driver_version") or self.driver_reg.get("version")
        self.driver_date = (self.driver_reg.get("date")
                            or (ctrl.get("driver_date") if ctrl.get("driver_date") else None))
        self.driver_inf = self.driver_reg.get("inf")
        self.driver_provider = self.driver_reg.get("provider")
        self.vbios = s.get("vbios")
        self.pcie_gen = s.get("pcie_gen_max")
        self.pcie_width = s.get("pcie_width_max")
        self.pstate = s.get("pstate")

        self.cap = Capabilities(self)

    def as_dict(self):
        return {
            "gpu_name": self.gpu_name, "is_galax": self.is_galax,
            "vendor": self.vendor_label, "subsys": self.subsys,
            "pnp": self.pnp, "device_id": self.device_id, "pci_id": self.pci_id,
            "vram_mb": self.vram_mb, "vram_type": self.vram_type,
            "bus_width": self.bus_width, "bandwidth": self.bandwidth,
            "driver_nv": self.driver_nv, "driver_win": self.driver_win,
            "driver_date": self.driver_date, "driver_inf": self.driver_inf,
            "driver_provider": self.driver_provider,
            "vbios": self.vbios, "pcie_gen": self.pcie_gen,
            "pcie_width": self.pcie_width,
        }


class Capabilities:
    """真实探测：哪些调节项在当前硬件/驱动上可用"""

    def __init__(self, ident: Identity):
        self.ident = ident
        s = ident.sample0 or {}
        self.power_limit = s.get("power_min") is not None and s.get("power_max") is not None
        self.power_min = s.get("power_min")
        self.power_max = s.get("power_max")
        self.power_default = s.get("power_default")
        self.clock_max = s.get("clock_core_max")
        self.mem_clock_max = s.get("clock_mem_max")
        self.temp_slowdown = s.get("temp_slowdown")

        # 风扇：读数来自 NVML 占空比；写入走 NVML SetFanSpeed_v2（需管理员）
        try:
            from . import fancontrol
            fc = fancontrol.get_controller().capability()
        except Exception as e:  # pragma: no cover
            fc = {"writable": False, "reason": f"风扇通道探测失败：{e}",
                  "rpm": None}
        self.fan_read = s.get("fan") is not None
        self.fan_write = bool(fc.get("writable"))
        self.fan_reason = fc.get("reason")
        self.fan_rpm = fc.get("rpm")

        # P-States：只读元数据（写入路径本版本不启用）
        ps = ident.nvapi.pstates() if ident.nvapi.ok else None
        self.pstates = ps
        self.oc_offset = False
        if ps and ps.get("supported"):
            self.oc_reason = ("NVAPI 报告 P-States 可编辑，但本版本不写入未公开结构体偏移，"
                              "频率调节通过 nvidia-smi 官方时钟锁定实现")
        else:
            self.oc_reason = (ps or {}).get("reason") or "NVAPI P-States 接口不可用"

        self.voltage = None
        try:
            self.voltage = ident.nvapi.voltage()
        except Exception:
            self.voltage = None

    def report(self):
        return {
            "power_limit": (self.power_limit, f"{self.power_min}–{self.power_max} W"),
            "core_clock": (self.clock_max is not None, f"最高 {self.clock_max} MHz"),
            "mem_clock": (self.mem_clock_max is not None, f"最高 {self.mem_clock_max} MHz"),
            "fan_write": (self.fan_write, self.fan_reason or "可写入"),
            "voltage": (self.voltage is not None,
                        f"{self.voltage:.3f} V" if self.voltage else "驱动未公开电压读数"),
            "oc_offset": (self.oc_offset, self.oc_reason),
        }


_identity = None


def get_identity(force=False):
    global _identity
    if _identity is None or force:
        _identity = Identity()
    return _identity