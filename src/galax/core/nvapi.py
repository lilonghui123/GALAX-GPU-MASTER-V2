"""NVAPI 封装（只读为主）：电压、温度传感器、P-States 能力、风扇控制能力探测

写入类接口（SetPstates20 / SetCoolerLevels）在未取得官方结构体保证时不启用，
一律通过 nvidia-smi 官方命令行完成，避免向驱动写入未经验证的数据。
"""
import ctypes
import struct
import threading
from ctypes import CFUNCTYPE, POINTER, byref, c_char_p, c_int, c_uint, c_void_p, create_string_buffer

FID = {
    "initialize": 0x0150E828,
    "iface_version": 0x01053FA5,
    "enum_gpus": 0xE5AC921F,
    "full_name": 0xCEEE8E9F,
    "thermal": 0xE3640A56,
    "tach": 0x5F608315,
    "cooler_get": 0xDA141340,
    "cooler_set": 0x891FA0AE,
    "pstates20_get": 0x6FF81213,
    "pstates20_set": 0x0F4DAE6B,
    "voltages": 0x465F9BCF,
    "current_pstate": 0x927DA4F6,
    "pci_ids": 0x2DDFB66E,
}

ERR = {
    0: "成功", -1: "未知错误", -2: "未找到库", -3: "未实现", -4: "API 未初始化",
    -5: "参数无效", -6: "未找到 NVIDIA 设备", -7: "枚举结束", -8: "句柄无效",
    -9: "结构体版本不兼容", -104: "接口不受支持", -105: "设置不存在",
}

# P-States 2.0 结构体（依据官方文档字段顺序：version/bIsEditable/numPstates/
# numClocks/numBaseVoltages + pstates[16]，单条 pstate 步长经实测为 456 字节）
PSTATES_SIZE = 7316
PSTATE_STRIDE = 456


class NvApi:
    def __init__(self):
        self.ok = False
        self.error = None
        self.lib = None
        self._f = {}
        self._gpu = None
        self._lock = threading.Lock()
        self.probe = {}
        try:
            self.lib = ctypes.WinDLL("nvapi64.dll")
            self._qi = self.lib.nvapi_QueryInterface
            self._qi.restype = c_void_p
            self._qi.argtypes = [c_uint]
            self._init()
        except OSError as e:
            self.error = f"未找到 nvapi64.dll：{e}"
        except Exception as e:  # pragma: no cover
            self.error = f"NVAPI 初始化异常：{e}"

    # ---------------------------------------------------------------- 内部
    def _ptr(self, key):
        if key in self._f:
            return self._f[key]
        p = self._qi(FID[key])
        self._f[key] = p
        return p

    def _call(self, key, restype, *argtypes):
        p = self._ptr(key)
        if not p:
            return None
        return CFUNCTYPE(restype, *argtypes)(p)

    def _init(self):
        f = self._call("initialize", c_int)
        if f is None:
            self.error = "NVAPI 入口缺失"
            return
        rc = f()
        if rc != 0:
            self.error = f"NVAPI 初始化失败（{ERR.get(rc, rc)}）"
            return
        h = (c_void_p * 64)()
        n = c_uint()
        enum = self._call("enum_gpus", c_int, POINTER(c_void_p), POINTER(c_uint))
        rc = enum(h, byref(n)) if enum else -1
        if rc != 0 or n.value == 0:
            self.error = f"枚举物理 GPU 失败（{ERR.get(rc, rc)}）"
            return
        self._gpu = h[0]
        self.ok = True
        v = create_string_buffer(64)
        fv = self._call("iface_version", c_int, c_char_p)
        self.iface = v.value.decode(errors="ignore") if fv and fv(v) == 0 else "unknown"
        self.full_name = self._full_name()

    def _full_name(self):
        f = self._call("full_name", c_int, c_void_p, c_char_p)
        b = create_string_buffer(96)
        if f and f(self._gpu, b) == 0:
            return b.value.decode(errors="ignore")
        return None

    # ---------------------------------------------------------------- 读取
    def thermal(self):
        """返回 (当前温度, 温度上限) —— NV_GPU_THERMAL_SETTINGS V1"""
        if not self.ok:
            return None
        size = 8 + 3 * 20
        buf = create_string_buffer(size + 32)
        struct.pack_into("<I", buf, 0, (1 << 16) | size)
        f = self._call("thermal", c_int, c_void_p, c_uint, c_void_p)
        if not f:
            return None
        rc = f(self._gpu, 0, byref(buf))
        if rc != 0:
            return None
        count = struct.unpack_from("<I", buf, 4)[0]
        if count < 1:
            return None
        controller, tmin, tmax, cur, target = struct.unpack_from("<5I", buf, 8)
        return {"temp": cur, "max": tmax, "min": tmin, "controller": controller}

    def voltage(self):
        """电压（微伏）。接口返回结构未公开时取唯一合理读数，不可信则返回 None"""
        if not self.ok:
            return None
        size = 76
        buf = create_string_buffer(size + 32)
        struct.pack_into("<I", buf, 0, (1 << 16) | size)
        f = self._call("voltages", c_int, c_void_p, c_void_p)
        if not f:
            return None
        rc = f(self._gpu, byref(buf))
        if rc != 0:
            return None
        words = struct.unpack_from("<%dI" % ((size - 8) // 4), buf, 8)
        cand = [w for w in words if 300000 <= w <= 1600000]
        if len(cand) == 1:
            return cand[0] / 1_000_000.0
        return None

    def pstates(self):
        """P-States 2.0 元数据（只读）：是否可编辑、P-State 数量、时钟域数量"""
        if not self.ok:
            return None
        buf = create_string_buffer(PSTATES_SIZE + 128)
        struct.pack_into("<I", buf, 0, (1 << 16) | PSTATES_SIZE)
        f = self._call("pstates20_get", c_int, c_void_p, c_void_p)
        if not f:
            return None
        rc = f(self._gpu, byref(buf))
        if rc != 0:
            return {"supported": False, "rc": rc, "reason": ERR.get(rc, str(rc))}
        raw = buf.raw
        version, editable, num_pstates, num_clocks, num_base_volt = struct.unpack_from("<5I", raw, 0)
        ids = []
        for i in range(min(num_pstates, 16)):
            off = 20 + i * PSTATE_STRIDE
            if off + 8 > len(raw):
                break
            pid, ed = struct.unpack_from("<II", raw, off)
            if pid > 15:
                break
            ids.append({"id": pid, "editable": bool(ed & 1)})
        return {
            "supported": True, "editable": bool(editable & 1),
            "num_pstates": num_pstates, "num_clocks": num_clocks,
            "num_base_voltages": num_base_volt, "pstates": ids,
        }

    def current_pstate(self):
        if not self.ok:
            return None
        v = c_uint()
        f = self._call("current_pstate", c_int, c_void_p, POINTER(c_uint))
        if f and f(self._gpu, byref(v)) == 0:
            return v.value
        return None

    def tach(self):
        if not self.ok:
            return None
        v = c_uint()
        f = self._call("tach", c_int, c_void_p, POINTER(c_uint))
        if f and f(self._gpu, byref(v)) == 0 and 0 < v.value < 12000:
            return v.value
        return None

    def cooler_probe(self):
        """风扇控制能力探测（多结构体尺寸尝试，全部失败即判定硬件不支持）"""
        if not self.ok:
            return {"supported": False, "reason": self.error or "NVAPI 不可用"}
        f = self._call("cooler_get", c_int, c_void_p, c_uint, c_void_p)
        if not f:
            return {"supported": False, "reason": "未找到显卡风扇控制接口"}
        tried = []
        for size in (728, 648, 152, 968, 8 + 20 * 36):
            buf = create_string_buffer(size + 64)
            struct.pack_into("<I", buf, 0, (1 << 16) | size)
            rc = f(self._gpu, 0, byref(buf))
            tried.append((size, rc))
            if rc == 0:
                count = struct.unpack_from("<I", buf, 4)[0]
                levels = []
                for i in range(min(count, 20)):
                    off = 8 + i * 36
                    if off + 36 > len(buf):
                        break
                    t, ctrl, dmin, dmax, cur, dpol, cpol, target, ctype = struct.unpack_from(
                        "<9I", buf, off)
                    if ctrl or target:
                        levels.append({"level": cur, "policy": cpol, "target": target})
                return {"supported": True, "coolers": levels}
        codes = "、".join(f"{s}→{ERR.get(rc, rc)}" for s, rc in tried)
        return {"supported": False,
                "reason": f"驱动返回不支持风扇写入（{codes}），本机型风扇由 VBIOS 自动控制"}

    def info(self):
        return {
            "ok": self.ok, "error": self.error,
            "iface": getattr(self, "iface", None),
            "full_name": getattr(self, "full_name", None),
        }


_singleton = None
_l = threading.Lock()


def get_nvapi():
    global _singleton
    with _l:
        if _singleton is None:
            _singleton = NvApi()
        return _singleton