"""NVML 封装：真实硬件遥测（NVIDIA 官方管理库）"""
import ctypes
import os
import threading
from ctypes import (POINTER, Structure, byref, c_char_p, c_int, c_uint, c_ulonglong,
                    c_void_p, create_string_buffer)

NVML_OK = 0
NVML_ERROR_NOT_SUPPORTED = 3
NVML_ERROR_NO_PERMISSION = 4

NVML_TEMPERATURE_GPU = 0
NVML_CLOCK_GRAPHICS = 0
NVML_CLOCK_SM = 1
NVML_CLOCK_MEM = 2
NVML_CLOCK_VIDEO = 3

ERROR_TEXT = {
    0: "成功", 1: "未初始化", 2: "无效参数", 3: "硬件不支持", 4: "权限不足",
    5: "显存不足", 6: "驱动未加载", 7: "设备不存在", 8: "无效值", 999: "未知错误",
}


class Memory(Structure):
    _fields_ = [("total", c_ulonglong), ("free", c_ulonglong), ("used", c_ulonglong)]


class Utilization(Structure):
    _fields_ = [("gpu", c_uint), ("memory", c_uint)]


class ProcessInfo(Structure):
    _fields_ = [("pid", c_uint), ("usedGpuMemory", c_ulonglong)]


class PciInfo(Structure):
    _fields_ = [("busIdLegacy", ctypes.c_char * 16),
                ("domain", c_uint), ("bus", c_uint), ("device", c_uint),
                ("pciDeviceId", c_uint), ("pciSubSystemId", c_uint),
                ("busId", ctypes.c_char * 32)]


class ClockInfo(Structure):
    _fields_ = [("graphics", c_uint), ("sm", c_uint), ("mem", c_uint), ("video", c_uint)]


class NvmlError(RuntimeError):
    pass


def _err(rc, what):
    return NvmlError(f"{what} 失败（NVML 错误 {rc}：{ERROR_TEXT.get(rc, '未知')}）")


class Nvml:
    """单例式 NVML 会话"""
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self.lib = None
        self.ready = False
        self.error = None
        self.device_count = 0
        self._load()

    # ---------------------------------------------------------------- 加载
    def _load(self):
        cands = []
        sysroot = os.environ.get("SystemRoot", r"C:\Windows")
        cands += [os.path.join(sysroot, "System32", "nvml.dll"),
                  os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                               "NVIDIA Corporation", "NVSMI", "nvml.dll")]
        path = next((p for p in cands if os.path.exists(p)), None)
        if not path:
            self.error = "未找到 nvml.dll（未安装 NVIDIA 驱动）"
            return
        try:
            self.lib = ctypes.WinDLL(path)
        except OSError as e:
            self.error = f"加载 nvml.dll 失败：{e}"
            return
        try:
            self._bind()
            rc = self.lib.nvmlInit_v2()
            if rc != NVML_OK:
                self.error = f"NVML 初始化失败（{ERROR_TEXT.get(rc, rc)}）"
                return
            cnt = c_uint()
            self.lib.nvmlDeviceGetCount_v2(byref(cnt))
            self.device_count = cnt.value
            self.ready = self.device_count > 0
            if not self.ready:
                self.error = "系统中没有 NVIDIA 显卡"
        except Exception as e:  # pragma: no cover
            self.error = f"NVML 初始化异常：{e}"

    def _bind(self):
        L = self.lib
        L.nvmlInit_v2.restype = c_int
        L.nvmlDeviceGetCount_v2.restype = c_int
        L.nvmlDeviceGetHandleByIndex_v2.restype = c_int
        L.nvmlDeviceGetName.restype = c_int
        L.nvmlDeviceGetMemoryInfo.restype = c_int
        L.nvmlDeviceGetUtilizationRates.restype = c_int
        L.nvmlDeviceGetTemperature.restype = c_int
        L.nvmlDeviceGetClockInfo.restype = c_int
        L.nvmlDeviceGetMaxClockInfo.restype = c_int
        L.nvmlDeviceGetPowerUsage.restype = c_int
        L.nvmlDeviceGetEnforcedPowerLimit.restype = c_int
        L.nvmlDeviceGetFanSpeed.restype = c_int
        L.nvmlDeviceGetPerformanceState.restype = c_int
        L.nvmlDeviceGetCurrPcieLinkGeneration.restype = c_int
        L.nvmlDeviceGetCurrPcieLinkWidth.restype = c_int
        L.nvmlDeviceGetMaxPcieLinkGeneration.restype = c_int
        L.nvmlDeviceGetMaxPcieLinkWidth.restype = c_int
        L.nvmlDeviceGetVbiosVersion.restype = c_int

    # ---------------------------------------------------------------- 设备
    def handle(self, index=0):
        h = c_void_p()
        rc = self.lib.nvmlDeviceGetHandleByIndex_v2(index, byref(h))
        if rc != NVML_OK:
            raise _err(rc, "获取 GPU 句柄")
        return h

    def _s(self, h, fname, *args):
        fn = getattr(self.lib, fname, None)
        if fn is None:
            return None
        try:
            return fn(h, *args)
        except Exception:
            return None

    def name(self, h):
        b = create_string_buffer(96)
        rc = self.lib.nvmlDeviceGetName(h, b, 96)
        return b.value.decode("utf-8", "ignore") if rc == NVML_OK else "NVIDIA GPU"

    def driver_version(self):
        b = create_string_buffer(96)
        rc = self.lib.nvmlSystemGetDriverVersion(b, 96)
        return b.value.decode() if rc == NVML_OK else None

    def vbios(self, h):
        b = create_string_buffer(96)
        rc = self._s(h, "nvmlDeviceGetVbiosVersion", b, 96)
        return b.value.decode() if rc == NVML_OK else None

    def _uint(self, h, fname, *extra):
        v = c_uint()
        rc = self._s(h, fname, *(extra + (byref(v),)))
        return v.value if rc == NVML_OK else None

    # ---------------------------------------------------------------- 快照
    def snapshot(self, index=0):
        if not self.ready:
            return None
        h = self.handle(index)
        d = {"index": index}

        d["name"] = self.name(h)
        d["driver"] = self.driver_version()
        d["vbios"] = self.vbios(h)

        mem = Memory()
        if self.lib.nvmlDeviceGetMemoryInfo(h, byref(mem)) == NVML_OK:
            d["mem_total"] = mem.total // (1024 * 1024)
            d["mem_used"] = mem.used // (1024 * 1024)
            d["mem_free"] = mem.free // (1024 * 1024)

        ut = Utilization()
        if self.lib.nvmlDeviceGetUtilizationRates(h, byref(ut)) == NVML_OK:
            d["gpu_util"] = ut.gpu
            d["mem_util"] = ut.memory

        t = c_uint()
        if self.lib.nvmlDeviceGetTemperature(h, NVML_TEMPERATURE_GPU, byref(t)) == NVML_OK:
            d["temp"] = t.value

        d["clock_core"] = self._uint(h, "nvmlDeviceGetClockInfo", NVML_CLOCK_GRAPHICS)
        d["clock_sm"] = self._uint(h, "nvmlDeviceGetClockInfo", NVML_CLOCK_SM)
        d["clock_mem"] = self._uint(h, "nvmlDeviceGetClockInfo", NVML_CLOCK_MEM)
        d["clock_video"] = self._uint(h, "nvmlDeviceGetClockInfo", NVML_CLOCK_VIDEO)
        d["clock_core_max"] = self._uint(h, "nvmlDeviceGetMaxClockInfo", NVML_CLOCK_GRAPHICS)
        d["clock_mem_max"] = self._uint(h, "nvmlDeviceGetMaxClockInfo", NVML_CLOCK_MEM)

        pw = c_uint()
        if self.lib.nvmlDeviceGetPowerUsage(h, byref(pw)) == NVML_OK:
            d["power"] = round(pw.value / 1000.0, 1)
        pl = c_uint()
        if self.lib.nvmlDeviceGetEnforcedPowerLimit(h, byref(pl)) == NVML_OK:
            d["power_limit"] = round(pl.value / 1000.0, 1)
        mn, mx = c_uint(), c_uint()
        if self._s(h, "nvmlDeviceGetPowerManagementLimitConstraints", byref(mn), byref(mx)) == NVML_OK:
            d["power_min"] = round(mn.value / 1000.0, 1)
            d["power_max"] = round(mx.value / 1000.0, 1)
        dl = c_uint()
        if self._s(h, "nvmlDeviceGetPowerManagementDefaultLimit", byref(dl)) == NVML_OK:
            d["power_default"] = round(dl.value / 1000.0, 1)

        fan = c_uint()
        if self.lib.nvmlDeviceGetFanSpeed(h, byref(fan)) == NVML_OK:
            d["fan"] = fan.value
        rpm = c_uint()
        if self._s(h, "nvmlDeviceGetFanSpeedRPM", byref(rpm)) == NVML_OK:
            d["fan_rpm"] = rpm.value
        nf = c_uint()
        if self._s(h, "nvmlDeviceGetNumFans", byref(nf)) == NVML_OK:
            d["fan_count"] = nf.value

        ps = c_uint()
        if self.lib.nvmlDeviceGetPerformanceState(h, byref(ps)) == NVML_OK:
            d["pstate"] = ps.value

        d["pcie_gen"] = self._uint(h, "nvmlDeviceGetCurrPcieLinkGeneration")
        d["pcie_width"] = self._uint(h, "nvmlDeviceGetCurrPcieLinkWidth")
        d["pcie_gen_max"] = self._uint(h, "nvmlDeviceGetMaxPcieLinkGeneration")
        d["pcie_width_max"] = self._uint(h, "nvmlDeviceGetMaxPcieLinkWidth")
        d["mem_bus"] = self._uint(h, "nvmlDeviceGetMemoryBusWidth")

        thr = c_uint()
        if self._s(h, "nvmlDeviceGetTemperatureThreshold", 0, byref(thr)) == NVML_OK:
            d["temp_slowdown"] = thr.value
        thr2 = c_uint()
        if self._s(h, "nvmlDeviceGetTemperatureThreshold", 1, byref(thr2)) == NVML_OK:
            d["temp_shutdown"] = thr2.value

        tr = c_ulonglong()
        if self._s(h, "nvmlDeviceGetCurrentClocksThrottleReasons", byref(tr)) == NVML_OK:
            d["throttle"] = tr.value

        en = c_ulonglong()
        if self._s(h, "nvmlDeviceGetTotalEnergyConsumption", byref(en)) == NVML_OK:
            d["energy_j"] = en.value / 1000.0

        brand = c_uint()
        if self._s(h, "nvmlDeviceGetBrand", byref(brand)) == NVML_OK:
            d["brand"] = brand.value

        pci = PciInfo()
        if self._s(h, "nvmlDeviceGetPciInfo", byref(pci)) == NVML_OK:
            d["pci_bus"] = f"{pci.bus:02X}:{pci.device:02X}.0"
            d["pci_id"] = f"{pci.pciDeviceId:08X}"
            d["pci_subsys"] = f"{pci.pciSubSystemId:08X}"

        d["processes"] = self.processes(h)
        return d

    def processes(self, h):
        out = []
        fn = getattr(self.lib, "nvmlDeviceGetGraphicsRunningProcesses", None)
        if fn is None:
            return out
        arr = (ProcessInfo * 96)()
        n = c_uint(96)
        rc = fn(h, byref(n), arr)
        if rc != NVML_OK:
            return out
        seen = set()
        for i in range(min(n.value, 96)):
            pid = arr[i].pid
            if pid in seen or pid == 0:
                continue
            seen.add(pid)
            mem = arr[i].usedGpuMemory
            # NVML_VALUE_NOT_AVAILABLE(0xFFFFFFFFFFFF) 表示 Windows WDDM 下不可用
            mb = None if mem >= 0xFFFFFFFFFFFF else mem // (1024 * 1024)
            out.append({"pid": pid, "mem_mb": mb})
        return out

    def throttle_reasons(self, value):
        """将节流位掩码翻译为中文原因"""
        if not value:
            return []
        table = [
            (0x0000000000000001, "GPU 空闲"),
            (0x0000000000000002, "应用时钟设置"),
            (0x0000000000000004, "软件功耗上限"),
            (0x0000000000000008, "硬件功耗上限"),
            (0x0000000000000010, "硬件温度上限"),
            (0x0000000000000020, "软件温度上限"),
            (0x0000000000000040, "硬件降频（电压/功耗）"),
            (0x0000000000000080, "硬件降频（外部）"),
            (0x0000000000000100, "同步增强"),
            (0x0000000000000200, "SW 热降频"),
            (0x0000000000000400, "显示时钟设置"),
            (0x0000000000000800, "显示空闲"),
            (0x0000000000001000, "显存频率上限"),
            (0x0000000000002000, "GPU 频率上限"),
            (0x0000000000004000, "电源刹车"),
        ]
        return [t for bit, t in table if value & bit]

    def shutdown(self):
        try:
            if self.lib:
                self.lib.nvmlShutdown()
        except Exception:
            pass


_singleton = None


def get_nvml():
    global _singleton
    with Nvml._lock:
        if _singleton is None:
            _singleton = Nvml()
        return _singleton