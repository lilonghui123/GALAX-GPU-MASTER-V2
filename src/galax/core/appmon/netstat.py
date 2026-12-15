"""按进程 TCP 流量（Windows TCP ESTATS）

系统没有直接给出“某进程每秒收发了多少字节”的用户态接口。可靠做法是
GetExtendedTcpTable 拿到连接与 PID，再用 GetPerTcpConnectionEStats 读每条连接的
累计收发字节并做差。该接口属于管理员权限能力：未提权时 Set 会返回
ERROR_ACCESS_DENIED(5)，此时如实返回不可用，界面上显示 N/A，绝不拿估算值冒充。
"""
import ctypes
import ctypes.wintypes as wt
import socket
import struct

iphlp = ctypes.WinDLL("iphlpapi", use_last_error=True)

TCP_TABLE_OWNER_PID_ALL = 5
MIB_TCP_STATE_ESTAB = 5
TcpConnectionEstatsData = 1


class MIB_TCPROW_OWNER_PID(ctypes.Structure):
    _fields_ = [("dwState", wt.DWORD), ("dwLocalAddr", wt.DWORD),
                ("dwLocalPort", wt.DWORD), ("dwRemoteAddr", wt.DWORD),
                ("dwRemotePort", wt.DWORD), ("dwOwningPid", wt.DWORD)]


class MIB_TCP6ROW_OWNER_PID(ctypes.Structure):
    _fields_ = [("ucLocalAddr", ctypes.c_ubyte * 16), ("dwLocalScopeId", wt.DWORD),
                ("dwLocalPort", wt.DWORD), ("ucRemoteAddr", ctypes.c_ubyte * 16),
                ("dwRemoteScopeId", wt.DWORD), ("dwRemotePort", wt.DWORD),
                ("dwState", wt.DWORD), ("dwOwningPid", wt.DWORD)]


class DATA_RW(ctypes.Structure):
    _fields_ = [("EnableCollection", ctypes.c_ubyte)]


class DATA_ROD(ctypes.Structure):
    _fields_ = [("DataBytesOut", ctypes.c_ulonglong), ("DataBytesIn", ctypes.c_ulonglong),
                ("DataSegsOut", ctypes.c_ulonglong), ("DataSegsIn", ctypes.c_ulonglong)]


iphlp.GetExtendedTcpTable.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.DWORD), wt.BOOL,
                                      wt.ULONG, wt.ULONG, wt.ULONG]
iphlp.GetPerTcpConnectionEStats.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG]
iphlp.SetPerTcpConnectionEStats.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG,
                                            ctypes.c_void_p, wt.ULONG, wt.ULONG]
iphlp.GetPerTcp6ConnectionEStats = iphlp.GetPerTcpConnectionEStats
iphlp.SetPerTcp6ConnectionEStats = iphlp.SetPerTcpConnectionEStats


def _table(family):
    size = wt.DWORD(0)
    iphlp.GetExtendedTcpTable(None, ctypes.byref(size), True, family,
                              TCP_TABLE_OWNER_PID_ALL, 0)
    if not size.value:
        return []
    buf = ctypes.create_string_buffer(size.value + 256)
    rc = iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), True, family,
                                   TCP_TABLE_OWNER_PID_ALL, 0)
    if rc != 0:
        return []
    n = ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0]
    if family == socket.AF_INET:
        addr = ctypes.addressof(buf) + 4
        rows = ctypes.cast(addr, ctypes.POINTER(MIB_TCPROW_OWNER_PID * n)).contents
    else:
        addr = ctypes.addressof(buf) + 4
        rows = ctypes.cast(addr, ctypes.POINTER(MIB_TCP6ROW_OWNER_PID * n)).contents
    return [rows[i] for i in range(n)]


def _port(v):
    return struct.unpack("<H", struct.pack(">H", v & 0xFFFF))[0]


def _key4(r):
    return ("4", r.dwLocalAddr, _port(r.dwLocalPort), r.dwRemoteAddr,
            _port(r.dwRemotePort), r.dwOwningPid)


def _key6(r):
    return ("6", bytes(r.ucLocalAddr), _port(r.dwLocalPort), bytes(r.ucRemoteAddr),
            _port(r.dwRemotePort), r.dwOwningPid)


class NetSampler:
    def __init__(self):
        from ..privilege import is_admin
        self.admin = is_admin()
        self.reason = ""
        self.cache = {}
        self.fail = 0
        self.enabled = True
        if not self.admin:
            self.enabled = False
            self.reason = "按进程网络统计依赖系统 TCP 统计接口，需要管理员权限"

    def _enable(self, row, family):
        rw = DATA_RW(1)
        fn = iphlp.SetPerTcp6ConnectionEStats if family == 6 else iphlp.SetPerTcpConnectionEStats
        return fn(ctypes.byref(row), TcpConnectionEstatsData,
                  ctypes.byref(rw), 0, ctypes.sizeof(rw),
                  None, 0, 0, None, 0, 0)

    def _read(self, row, family):
        rod = DATA_ROD()
        fn = iphlp.GetPerTcp6ConnectionEStats if family == 6 else iphlp.GetPerTcpConnectionEStats
        rc = fn(ctypes.byref(row), TcpConnectionEstatsData,
                None, 0, 0, None, 0, 0,
                ctypes.byref(rod), 0, ctypes.sizeof(rod))
        if rc != 0:
            return None
        return int(rod.DataBytesIn), int(rod.DataBytesOut)

    def poll(self):
        """返回 (每个 PID 的增量 (in, out), 是否可用)。增量单位字节。"""
        if not self.enabled:
            return {}, False
        try:
            rows = []
            for r in _table(socket.AF_INET):
                if r.dwState == MIB_TCP_STATE_ESTAB:
                    rows.append((_key4(r), r, 4))
            for r in _table(socket.AF_INET6):
                if r.dwState == MIB_TCP_STATE_ESTAB:
                    rows.append((_key6(r), r, 6))
        except Exception:
            return {}, False

        delta = {}
        seen = set()
        denied = False
        for key, row, family in rows:
            pid = key[-1]
            seen.add(key)
            prev = self.cache.get(key)
            if prev is None:
                rc = self._enable(row, family)
                if rc == 5:
                    denied = True
                    break
                if rc != 0:
                    self.cache[key] = (0, 0)
                    continue
                self.cache[key] = (0, 0)
                continue
            cur = self._read(row, family)
            if cur is None:
                continue
            d_in = max(0, cur[0] - prev[0])
            d_out = max(0, cur[1] - prev[1])
            self.cache[key] = cur
            if d_in or d_out:
                acc = delta.setdefault(pid, [0, 0])
                acc[0] += d_in
                acc[1] += d_out
        if denied:
            self.enabled = False
            self.reason = "系统拒绝访问按进程网络统计（需要管理员权限）"
            return {}, False
        if len(self.cache) > 4000:                    # 防止长跑累积
            for k in list(self.cache):
                if k not in seen:
                    del self.cache[k]
        return {pid: (v[0], v[1]) for pid, v in delta.items()}, True
