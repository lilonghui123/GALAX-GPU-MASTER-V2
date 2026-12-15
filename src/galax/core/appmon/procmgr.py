"""进程处置与开机启动项管理

安全边界：
  * 系统关键进程与安全软件一律拒绝结束（csrss / wininit / winlogon / services /
    lsass / smss / svchost / MsMpEng / SecurityHealthService 等）
  * 结束操作由界面做两次确认，本模块只做能力与安全校验
"""
import ctypes
import os
import shutil
import struct
import time

CRITICAL_NAMES = {
    "system", "system idle process", "registry", "memory compression", "smss.exe",
    "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe", "lsass.exe",
    "svchost.exe", "fontdrvhost.exe", "dwm.exe", "explorer.exe", "spoolsv.exe",
    "audiodg.exe", "sihost.exe", "ctfmon.exe", "msmpeng.exe", "nissrv.exe",
    "securityhealthservice.exe", "securityhealthsystray.exe", "wininit.exe",
    "trustedinstaller.exe", "wuauserv.exe", "lsm.exe", "sppsvc.exe", "wudfhost.exe",
    "dllhost.exe", "runtimebroker.exe", "wscbroker.exe", "sgrmbroker.exe",
}

_DENY_PATH = ("c:\\windows\\system32\\", "c:\\windows\\syswow64\\",
              "c:\\windows\\winsxs\\", "c:\\windows\\systemapps\\")


def check_kill(pid, name="", exe=""):
    """返回 (是否允许, 原因)"""
    try:
        pid = int(pid)
    except Exception:
        return False, "无效的进程 ID"
    if pid in (0, 4):
        return False, "系统空闲/内核进程不可结束"
    if pid == os.getpid():
        return False, "不能结束监控程序自身"
    low = (name or "").lower()
    if low in CRITICAL_NAMES:
        return False, "系统关键进程受保护，禁止结束"
    low_exe = (exe or "").lower()
    for p in _DENY_PATH:
        if low_exe.startswith(p):
            return False, "系统目录下的进程受保护，禁止结束"
    return True, ""


def kill_process(pid, name="", exe=""):
    ok, reason = check_kill(pid, name, exe)
    if not ok:
        return False, reason
    try:
        import psutil
        p = psutil.Process(int(pid))
        kids = []
        try:
            kids = p.children(recursive=True)
        except Exception:
            kids = []
        p.terminate()
        try:
            p.wait(timeout=3)
        except Exception:
            p.kill()
        for k in kids:
            try:
                k.kill()
            except Exception:
                pass
        return True, "已结束"
    except Exception as e:
        return False, f"结束失败：{e.__class__.__name__}（可能需要管理员权限）"


# ------------------------------------------------------------------ 启动项
import winreg

_USER_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APPROVED_RUN = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
_APPROVED_RUN32 = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32"
_APPROVED_FOLDER = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"


def _startup_dirs():
    dirs = []
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        dirs.append(("用户", os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup")))
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    dirs.append(("公共", os.path.join(programdata,
                                      r"Microsoft\Windows\Start Menu\Programs\Startup")))
    return dirs


def _approved_bytes(enabled):
    data = bytearray(12)
    data[0] = 2 if enabled else 3
    ts = int((time.time() + 11644473600) * 1e7)
    data[4:12] = struct.pack("<Q", ts)
    return bytes(data)


def _approved_state(hive, key_path, value_name):
    try:
        with winreg.OpenKey(hive, key_path) as k:
            data, _ = winreg.QueryValueEx(k, value_name)
        if isinstance(data, (bytes, bytearray)) and len(data) >= 1:
            return data[0] not in (3, 5, 7, 9)
    except Exception:
        pass
    return True


def _set_approved(hive, key_path, value_name, enabled):
    try:
        with winreg.CreateKeyEx(hive, key_path, 0, winreg.KEY_ALL_ACCESS) as k:
            winreg.SetValueEx(k, value_name, 0, winreg.REG_BINARY, _approved_bytes(enabled))
        return True, ""
    except PermissionError:
        return False, "需要管理员权限才能修改该启动项"
    except Exception as e:
        return False, f"修改失败：{e}"


def startup_items():
    """返回 list[dict]：name / command / source / scope / enabled / kind / ref"""
    out = []
    for scope, hive, run_key, app_key in (
            ("当前用户", winreg.HKEY_CURRENT_USER, _USER_RUN, _APPROVED_RUN),
            ("所有用户", winreg.HKEY_LOCAL_MACHINE, _USER_RUN, _APPROVED_RUN)):
        try:
            with winreg.OpenKey(hive, run_key, 0, winreg.KEY_READ) as k:
                i = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    out.append({
                        "name": name, "command": str(val), "source": "注册表 Run",
                        "scope": scope, "kind": "registry", "enabled":
                            _approved_state(hive, app_key, name),
                        "ref": (hive, app_key, name),
                    })
        except Exception:
            pass

    for scope, folder in _startup_dirs():
        disabled_dir = os.path.join(folder, "GALAX-Disabled")
        for base, enabled in ((folder, True), (disabled_dir, False)):
            if not os.path.isdir(base):
                continue
            for fn in sorted(os.listdir(base)):
                if fn.lower() == "desktop.ini":
                    continue
                full = os.path.join(base, fn)
                if not os.path.isfile(full):
                    continue
                out.append({
                    "name": fn, "command": full, "source": "启动文件夹",
                    "scope": scope, "kind": "folder", "enabled": enabled,
                    "ref": full,
                })
    return out


def set_startup_enabled(item, enabled):
    if item.get("kind") == "registry":
        hive, key_path, name = item["ref"]
        return _set_approved(hive, key_path, name, enabled)
    path = item["ref"]
    folder = os.path.dirname(path)
    if os.path.basename(folder) == "GALAX-Disabled":
        target_dir = os.path.dirname(folder)
    else:
        target_dir = os.path.join(folder, "GALAX-Disabled")
    try:
        os.makedirs(target_dir, exist_ok=True)
        shutil.move(path, os.path.join(target_dir, os.path.basename(path)))
        return True, ""
    except PermissionError:
        return False, "需要管理员权限才能移动该启动项"
    except Exception as e:
        return False, f"操作失败：{e}"


def open_location(path):
    try:
        if os.path.isdir(path):
            os.startfile(path)
        elif os.path.isfile(path):
            ctypes.windll.shell32.ShellExecuteW(None, "open", "explorer.exe",
                                                f'/select,"{path}"', None, 1)
        else:
            return False
    except Exception:
        return False
    return True
