"""权限：管理员检测与提权重启"""
import ctypes
import os
import subprocess
import sys

from ..core import logbook


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def exe_path():
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "main.py"))


def relaunch_as_admin(extra_args=None):
    """以管理员身份启动新实例（UAC 由用户确认），成功返回 True"""
    args = list(extra_args or [])
    if getattr(sys, "frozen", False):
        target = sys.executable
        params = subprocess.list2cmdline(args)
    else:
        target = sys.executable
        params = subprocess.list2cmdline([exe_path()] + args)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
        logbook.log(f"请求管理员权限：ShellExecuteW -> {rc}")
        return rc > 32
    except Exception as e:
        logbook.log(f"提权失败：{e}", "error")
        return False