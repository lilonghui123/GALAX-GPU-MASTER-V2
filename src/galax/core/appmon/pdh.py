"""PDH（性能数据助手）轻量封装

Windows 的 GPU 进程数据只能从性能计数器拿到：
    \\GPU Engine(*)\\Utilization Percentage     每个进程在每个引擎上的占用
    \\GPU Process Memory(*)\\Dedicated Usage    每个进程的专用显存（字节）

注意两个实测坑：
1. PdhGetFormattedCounterArrayW 首次返回的缓冲区大小并不总是够用，
   直接按它分配会踩到 PDH 内部越界并让进程静默退出；这里统一给足冗余。
2. PdhAddEnglishCounterW 在中文系统上可用，失败时回退到本地化 PdhAddCounterW。
"""
import ctypes
import ctypes.wintypes as wt
import threading

PDH_FMT_DOUBLE = 0x00000200
PDH_FMT_NOSCALE = 0x00001000
PDH_MORE_DATA = 0x800007D2
PDH_NO_DATA = 0x800007D5

_dll = None
_lock = threading.Lock()


def _pdh():
    global _dll
    if _dll is None:
        d = ctypes.WinDLL("pdh")
        d.PdhOpenQueryW.argtypes = [wt.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wt.HANDLE)]
        d.PdhOpenQueryW.restype = wt.LONG
        d.PdhAddEnglishCounterW.argtypes = [wt.HANDLE, wt.LPCWSTR, ctypes.c_size_t,
                                           ctypes.POINTER(wt.HANDLE)]
        d.PdhAddEnglishCounterW.restype = wt.LONG
        d.PdhAddCounterW.argtypes = [wt.HANDLE, wt.LPCWSTR, ctypes.c_size_t,
                                     ctypes.POINTER(wt.HANDLE)]
        d.PdhAddCounterW.restype = wt.LONG
        d.PdhCollectQueryData.argtypes = [wt.HANDLE]
        d.PdhCollectQueryData.restype = wt.LONG
        d.PdhGetFormattedCounterArrayW.argtypes = [wt.HANDLE, wt.DWORD,
                                                   ctypes.POINTER(wt.DWORD),
                                                   ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
        d.PdhGetFormattedCounterArrayW.restype = wt.LONG
        d.PdhCloseQuery.argtypes = [wt.HANDLE]
        d.PdhCloseQuery.restype = wt.LONG
        _dll = d
    return _dll


class _FmtCounterValue(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("longValue", wt.LONG), ("doubleValue", ctypes.c_double),
                    ("largeValue", ctypes.c_longlong), ("WideStringValue", wt.LPWSTR)]

    _fields_ = [("CStatus", wt.DWORD), ("u", _U)]


class _Item(ctypes.Structure):
    _fields_ = [("szName", wt.LPWSTR), ("FmtValue", _FmtCounterValue)]


class Counter:
    """单个计数器（挂在某个 Query 上）"""

    def __init__(self, query, path):
        self.path = path
        self.handle = wt.HANDLE()
        d = _pdh()
        rc = d.PdhAddEnglishCounterW(query.handle, path, 0, ctypes.byref(self.handle))
        if rc != 0:
            rc = d.PdhAddCounterW(query.handle, path, 0, ctypes.byref(self.handle))
        self.ok = rc == 0

    def values(self):
        """{实例名: 数值}；失败返回空字典，绝不返回伪造数据"""
        if not self.ok:
            return {}
        d = _pdh()
        size = wt.DWORD(0)
        count = wt.DWORD(0)
        rc = d.PdhGetFormattedCounterArrayW(self.handle, PDH_FMT_DOUBLE,
                                            ctypes.byref(size), ctypes.byref(count), None)
        if (rc & 0xFFFFFFFF) not in (PDH_MORE_DATA, 0):
            return {}
        capacity = max(size.value * 4, 64 * 1024)
        for _ in range(3):
            buf = ctypes.create_string_buffer(capacity)
            need = wt.DWORD(capacity)
            got = wt.DWORD(0)
            rc = d.PdhGetFormattedCounterArrayW(
                self.handle, PDH_FMT_DOUBLE, ctypes.byref(need), ctypes.byref(got), buf)
            if rc == 0:
                arr = ctypes.cast(buf, ctypes.POINTER(_Item))
                out = {}
                for i in range(got.value):
                    item = arr[i]
                    if item.FmtValue.CStatus & 0xC0000000:
                        continue
                    out[item.szName] = item.FmtValue.u.doubleValue
                return out
            if (rc & 0xFFFFFFFF) != PDH_MORE_DATA:
                return {}
            capacity = int(need.value or capacity) + 64 * 1024
        return {}


class Query:
    def __init__(self):
        self.handle = wt.HANDLE()
        rc = _pdh().PdhOpenQueryW(None, 0, ctypes.byref(self.handle))
        self.ok = rc == 0
        self.counters = []

    def add(self, path):
        c = Counter(self, path)
        self.counters.append(c)
        return c

    def collect(self):
        if not self.ok:
            return False
        return _pdh().PdhCollectQueryData(self.handle) == 0

    def close(self):
        if self.ok:
            with _lock:
                try:
                    _pdh().PdhCloseQuery(self.handle)
                except Exception:
                    pass
            self.ok = False
