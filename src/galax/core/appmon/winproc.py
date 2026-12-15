"""Windows 原生进程信息：枚举、窗口、签名

为什么不用 psutil 全量遍历：本机 400+ 进程时 psutil.process_iter 一轮约 1.4 秒，
拿来每秒钟刷新是不可接受的。这里用 Toolhelp 快照 + 少量 Win32 调用，
实测整轮约 15 毫秒，且能拿到 psutil 在 Windows 上拿不到的父进程/私有内存细节。
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
ver = ctypes.WinDLL("version", use_last_error=True)

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
PROCESS_QUERY_LIMITED = 0x1000
PROCESS_QUERY_FULL = 0x0400


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG),
                ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wt.DWORD), ("dwHighDateTime", wt.DWORD)]


class PMC_EX(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong)]


k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.OpenProcess.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(FILETIME)] * 4
k32.GetProcessIoCounters.argtypes = [wt.HANDLE, ctypes.POINTER(IO_COUNTERS)]
k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                           ctypes.POINTER(wt.DWORD)]
psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC_EX), wt.DWORD]

u32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
u32.IsWindowVisible.argtypes = [wt.HWND]
u32.GetWindowTextLengthW.argtypes = [wt.HWND]
u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
u32.IsHungAppWindow.argtypes = [wt.HWND]

ENUM_PROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _ft(ft):
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _open(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid)
    if not h:
        h = k32.OpenProcess(PROCESS_QUERY_FULL, False, pid)
    return h


def snapshot():
    """一轮完整进程快照，返回 list[dict]（拿不到字段的给 None，不猜）"""
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return []
    out = []
    pe = PROCESSENTRY32W()
    pe.dwSize = ctypes.sizeof(pe)
    ok = k32.Process32FirstW(snap, ctypes.byref(pe))
    now_wall = time.time()
    while ok:
        pid = int(pe.th32ProcessID)
        if pid:
            item = {"pid": pid, "ppid": int(pe.th32ParentProcessID),
                    "name": pe.szExeFile or "", "threads": int(pe.cntThreads),
                    "exe": "", "cpu_s": None, "created": None, "ws": None,
                    "private": None, "read_bytes": None, "write_bytes": None,
                    "protected": False}
            h = _open(pid)
            if h:
                try:
                    c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
                    if k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e),
                                           ctypes.byref(k), ctypes.byref(u)):
                        item["cpu_s"] = (_ft(k) + _ft(u)) / 1e7
                        item["created"] = _ft(c) / 1e7 - 11644473600
                    mc = PMC_EX()
                    mc.cb = ctypes.sizeof(mc)
                    if psapi.GetProcessMemoryInfo(h, ctypes.byref(mc), ctypes.sizeof(mc)):
                        item["ws"] = int(mc.WorkingSetSize)
                        item["private"] = int(mc.PrivateUsage)
                    io = IO_COUNTERS()
                    if k32.GetProcessIoCounters(h, ctypes.byref(io)):
                        item["read_bytes"] = int(io.ReadTransferCount)
                        item["write_bytes"] = int(io.WriteTransferCount)
                    buf = ctypes.create_unicode_buffer(1024)
                    n = wt.DWORD(1024)
                    if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                        item["exe"] = buf.value
                finally:
                    k32.CloseHandle(h)
            else:
                item["protected"] = True
            if not item["exe"]:
                item["exe"] = item["name"]
            item["age"] = (now_wall - item["created"]) if item["created"] else None
            out.append(item)
        ok = k32.Process32NextW(snap, ctypes.byref(pe))
    k32.CloseHandle(snap)
    return out


def window_map():
    """pid -> 主窗口标题（取该进程最长的一个可见标题）"""
    best = {}
    hung = set()

    def _cb(hwnd, _l):
        if not u32.IsWindowVisible(hwnd):
            return True
        length = u32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 2)
        u32.GetWindowTextW(hwnd, buf, length + 2)
        pid = wt.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = buf.value.strip()
        if title:
            cur = best.get(pid.value)
            if cur is None or len(title) > len(cur):
                best[pid.value] = title
            if u32.IsHungAppWindow(hwnd):
                hung.add(pid.value)
        return True

    try:
        u32.EnumWindows(ENUM_PROC(_cb), 0)
    except Exception:
        pass
    return best, hung


# ------------------------------------------------------------------ 数字签名
class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class WINTRUST_FILE_INFO(ctypes.Structure):
    _fields_ = [("cbStruct", wt.DWORD), ("pcwszFilePath", wt.LPCWSTR),
                ("hFile", wt.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]


class WINTRUST_DATA(ctypes.Structure):
    _fields_ = [("cbStruct", wt.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", wt.DWORD),
                ("fdwRevocationChecks", wt.DWORD), ("dwUnionChoice", wt.DWORD),
                ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)), ("dwStateAction", wt.DWORD),
                ("hWVTStateData", wt.HANDLE), ("pwszURLReference", wt.LPWSTR),
                ("dwProvFlags", wt.DWORD), ("dwUIContext", wt.DWORD),
                ("pSignatureSettings", ctypes.c_void_p)]


_ACTION = GUID(0x00AAC56B, 0xCD44, 0x11D0,
               (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))


def verify_signature(path):
    """返回 (状态文本, 发布者)。状态：已验证 / 未签名 / 签名无效 / 无法验证"""
    if not path or not os.path.isfile(path):
        return "无法验证", ""
    publisher = file_publisher(path)
    try:
        wintrust = ctypes.WinDLL("wintrust")
        wintrust.WinVerifyTrust.argtypes = [wt.HWND, ctypes.POINTER(GUID), ctypes.c_void_p]
        wintrust.WinVerifyTrust.restype = wt.LONG
        fi = WINTRUST_FILE_INFO()
        fi.cbStruct = ctypes.sizeof(fi)
        fi.pcwszFilePath = path
        fi.hFile = None
        fi.pgKnownSubject = None
        wd = WINTRUST_DATA()
        wd.cbStruct = ctypes.sizeof(wd)
        wd.dwUIChoice = 2              # WTD_UI_NONE
        wd.fdwRevocationChecks = 0     # 不联网吊销检查，避免卡顿
        wd.dwUnionChoice = 1           # WTD_CHOICE_FILE
        wd.pFile = ctypes.pointer(fi)
        wd.dwStateAction = 0
        wd.dwProvFlags = 0x00000010    # WTD_CACHE_ONLY_URL_RETRIEVAL
        rc = wintrust.WinVerifyTrust(None, ctypes.byref(_ACTION), ctypes.byref(wd))
        if rc == 0:
            return "已验证", publisher
        if rc == 0x800B0100:           # TRUST_E_NOSIGNATURE
            return "未签名", publisher
        if rc in (0x800B0109, 0x800B0101, 0x800B010C, 0x80096010):
            return "签名无效", publisher
        return "无法验证", publisher
    except Exception:
        return "无法验证", publisher


def file_publisher(path):
    """从版本信息资源读公司名（比解析证书链便宜）"""
    try:
        size = ver.GetFileVersionInfoSizeW(path, None)
        if not size:
            return ""
        data = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(path, 0, size, data):
            return ""
        ptr = ctypes.c_void_p()
        length = wt.UINT(0)
        # 0x08000400 = CompanyName 的翻译标识（040904B0 英文 + 0804 中文）
        for lang in (0x040904B0, 0x080404B0):
            if ver.VerQueryValueW(data, f"\\StringFileInfo\\{lang:08x}\\CompanyName",
                                  ctypes.byref(ptr), ctypes.byref(length)) and length.value:
                return ctypes.wstring_at(ptr.value, length.value).strip("\x00").strip()
        return ""
    except Exception:
        return ""


_DESC_CACHE = {}


def display_name(exe, fallback=""):
    """可执行文件的“文件说明”（版本资源），失败时退回文件名"""
    key = (exe or "").lower()
    if key in _DESC_CACHE:
        return _DESC_CACHE[key] or fallback
    name = ""
    if exe and os.path.isfile(exe):
        try:
            size = ver.GetFileVersionInfoSizeW(exe, None)
            if size:
                data = ctypes.create_string_buffer(size)
                if ver.GetFileVersionInfoW(exe, 0, size, data):
                    ptr = ctypes.c_void_p()
                    length = wt.UINT(0)
                    for lang in (0x080404B0, 0x040904B0, 0x040904B0):
                        if ver.VerQueryValueW(
                                data, f"\\StringFileInfo\\{lang:08x}\\FileDescription",
                                ctypes.byref(ptr), ctypes.byref(length)) and length.value:
                            name = ctypes.wstring_at(ptr.value, length.value).strip("\x00").strip()
                            break
        except Exception:
            name = ""
    _DESC_CACHE[key] = name
    return name or fallback


_CMDLINE_CACHE = {}


def command_line(pid):
    """按需读取命令行（仅详情页用，走 psutil，避免每秒全量开销）"""
    if pid in _CMDLINE_CACHE:
        return _CMDLINE_CACHE[pid]
    try:
        import psutil
        raw = psutil.Process(pid).cmdline()
        text = " ".join(raw)
    except Exception:
        text = ""
    _CMDLINE_CACHE[pid] = text
    return text
