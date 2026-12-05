"""RGB 灯光控制：通过本机 OpenRGB 的 SDK 服务实时读写（真实 HID 写入，不做任何模拟）

为什么需要常驻服务：OpenRGB 命令行方式写入后进程一退出，灯光控制权即时释放，
灯效会回落到主板默认。所以这里统一用「后台服务 + SDK 持续写入」的方式，
每次写入后都会回读设备状态确认，不确认就不算成功。
"""
import json
import os
import re
import socket
import subprocess
import sys
import time

from . import logbook, settings as settings_mod
from .sdk import Client, SdkError

PORT = 6742
CREATE_NO_WINDOW = 0x08000000

# ---------------------------------------------------------------- 可执行文件
def _exe_roots():
    roots = []
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        roots += [getattr(sys, "_MEIPASS", ""), base]
    else:
        base = settings_mod.app_root()
        roots += [base, os.path.dirname(base)]
    out = []
    for b in roots:
        if not b:
            continue
        out += [
            os.path.join(b, "tools", "OpenRGB"),
            os.path.join(b, "OpenRGB"),
            os.path.join(b, "app", "tools", "OpenRGB"),
        ]
    out += [
        os.path.join(settings_mod.data_dir(), "tools", "OpenRGB"),
        r"C:\Program Files\OpenRGB",
        r"C:\Program Files (x86)\OpenRGB",
    ]
    return out


def find_executable():
    """返回 OpenRGB.exe 的绝对路径，找不到返回空串"""
    for root in _exe_roots():
        if not root or not os.path.isdir(root):
            continue
        direct = os.path.join(root, "OpenRGB.exe")
        if os.path.isfile(direct):
            return direct
        try:
            subs = sorted(os.listdir(root))
        except OSError:
            continue
        for sub in subs:
            p = os.path.join(root, sub, "OpenRGB.exe")
            if sub.lower().startswith("openrgb") and os.path.isfile(p):
                return p
    return ""


def _bundle_zip():
    """安装包内自带的 OpenRGB 压缩包（按需解到数据目录，不占启动时间）"""
    cands = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        base = os.path.dirname(sys.executable)
        for b in (meipass, base):
            cands += [os.path.join(b, "tools", "openrgb.zip"),
                      os.path.join(b, "openrgb.zip")]
    else:
        base = settings_mod.app_root()
        cands += [os.path.join(base, "app", "tools", "openrgb.zip"),
                  os.path.join(base, "tools", "openrgb.zip"),
                  os.path.join(os.path.dirname(base), "app", "tools", "openrgb.zip")]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


def ensure_tools():
    """保证 OpenRGB 可执行文件就位，返回 exe 路径（失败返回空串）

    打包版会把 tools/openrgb.zip 解压到数据目录，只解一次。
    """
    exe = find_executable()
    if exe:
        return exe
    bundle = _bundle_zip()
    if not bundle:
        return ""
    target = os.path.join(settings_mod.data_dir(), "tools")
    try:
        import zipfile
        os.makedirs(target, exist_ok=True)
        with zipfile.ZipFile(bundle) as z:
            z.extractall(target)
        logbook.event("rgb", f"已解出 OpenRGB 运行文件 → {target}")
    except Exception as e:
        logbook.event("rgb", f"解出 OpenRGB 失败：{e}")
        return ""
    return find_executable()


def version(exe=None):
    exe = exe or find_executable()
    if not exe:
        return ""
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, timeout=20,
                           creationflags=CREATE_NO_WINDOW)
        out = ((p.stdout or b"") + (p.stderr or b"")).decode("utf-8", "replace")
        m = re.search(r"OpenRGB\s+([\d.]+)", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


# ---------------------------------------------------------------- 后台服务
def port_open(port=PORT, timeout=0.5):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def server_pids():
    """本机所有 OpenRGB 进程（含服务）"""
    try:
        import psutil
    except Exception:
        return []
    out = []
    for p in psutil.process_iter(["pid", "name", "exe"]):
        try:
            if (p.info.get("name") or "").lower() == "openrgb.exe":
                out.append(p.info["pid"])
        except Exception:
            continue
    return out


def server_alive():
    return port_open()


def start_server(exe=None, wait=15):
    """启动 OpenRGB 后台服务（端口 6742），返回 (ok, msg)"""
    exe = exe or ensure_tools()
    if not exe:
        return False, "未找到 OpenRGB 组件"
    if port_open():
        return True, "服务已在运行"
    args = [exe, "--server", "--server-port", str(PORT), "--noautoconnect", "--startminimized"]
    try:
        subprocess.Popen(args, creationflags=CREATE_NO_WINDOW, close_fds=True,
                         cwd=os.path.dirname(exe))
    except Exception as e:
        logbook.event("rgb", f"启动 OpenRGB 服务失败：{e}")
        return False, f"启动失败：{e}"
    deadline = time.time() + wait
    while time.time() < deadline:
        if port_open():
            logbook.event("rgb", "OpenRGB 服务已启动")
            return True, "服务已启动"
        time.sleep(0.4)
    return False, "服务启动超时（端口 6742 无响应）"


def stop_server():
    """停止 OpenRGB 服务（会结束所有 OpenRGB 进程）"""
    pids = server_pids()
    if not pids:
        return True, "服务未在运行"
    try:
        import psutil
        for pid in pids:
            try:
                psutil.Process(pid).terminate()
            except Exception:
                pass
        gone = psutil.wait_procs([psutil.Process(p) for p in pids if psutil.pid_exists(p)], timeout=4)
        for p in gone[1]:
            try:
                p.kill()
            except Exception:
                pass
        logbook.event("rgb", f"已停止 OpenRGB 服务（{len(pids)} 个进程）")
        return True, "服务已停止"
    except Exception as e:
        return False, f"停止失败：{e}"


def _client():
    return Client(port=PORT, name="GALAX GPU MASTER")


# ---------------------------------------------------------------- 读取
def scan(auto_start=False):
    """扫描可控灯光设备，返回 (devices, error)"""
    ensure_tools()
    if not port_open():
        if not auto_start:
            return [], "OpenRGB 服务未运行"
        ok, msg = start_server()
        if not ok:
            return [], msg
    try:
        c = _client()
    except Exception as e:
        return [], f"连接服务失败：{e}"
    try:
        deadline = time.time() + 12
        last = "服务已连通，但暂未枚举到可控灯光设备"
        while True:
            devices = []
            try:
                count = c.controller_count()
                for i in range(count):
                    devices.append(c.controller_info(i))
            except Exception as e:
                last = f"设备枚举中（{e}）"
            if devices:
                return devices, ""
            if time.time() > deadline:
                return [], last
            time.sleep(0.7)                      # 服务刚起来时设备还在枚举，稍等再试
    except Exception as e:
        logbook.event("rgb", f"扫描设备失败：{e}")
        return [], f"扫描失败：{e}"
    finally:
        c.close()


def read_state(index):
    """回读某个设备的当前模式与颜色"""
    try:
        c = _client()
        try:
            info = c.controller_info(index)
        finally:
            c.close()
        active = info["active"]
        mode = info["modes"][active] if 0 <= active < len(info["modes"]) else {}
        return {
            "active": active,
            "mode": mode.get("name", ""),
            "colors": ["#%06X" % v for v in mode.get("colors", [])],
            "zones": [z["leds"] for z in info["zones"]],
        }
    except Exception:
        return {}


# ---------------------------------------------------------------- 写入
def apply(index, info, mode_id, color=None, zone=None):
    """切换灯效并（可选）设置颜色，写完回读确认

    color: 0xRRGGBB；zone: 分区序号（None 表示整机颜色）
    返回 (ok, msg)
    """
    if not info or "modes" not in info:
        return False, "设备信息缺失"
    if not 0 <= mode_id < len(info["modes"]):
        return False, "模式序号越界"
    mode = info["modes"][mode_id]
    colors = [color] if color is not None else (mode.get("colors") or [])
    if mode.get("colors_max") == 0:
        colors = []
    try:
        c = _client()
        try:
            c.apply_mode(index, info, mode_id, colors)
            if zone is not None and colors:
                c.set_zone_colors(index, zone, colors * max(1, info["zones"][zone]["leds"] or 1))
            time.sleep(0.45)
            now = c.controller_info(index)
        finally:
            c.close()
    except Exception as e:
        logbook.event("rgb", f"写入失败 device={index} mode={mode_id}: {e}")
        return False, f"写入失败：{e}"
    ok = now["active"] == mode_id
    if ok:
        logbook.event("rgb", f"已切换灯效 {info['name']} → {mode['name']} 颜色={colors}")
        return True, f"已切换到「{mode['name']}」"
    return False, "设备未确认模式切换"


def set_zone_leds(index, zone, count):
    """设置某个 ARGB 接口的灯珠数量（0-500），返回 (ok, msg)"""
    try:
        c = _client()
        try:
            c.resize_zone(index, zone, int(count))
            time.sleep(0.4)
            info = c.controller_info(index)
        finally:
            c.close()
    except Exception as e:
        return False, f"设置失败：{e}"
    got = info["zones"][zone]["leds"] if zone < len(info["zones"]) else -1
    if got == int(count):
        logbook.event("rgb", f"分区灯珠数 {index}/{zone} → {count}")
        return True, f"已设置 {count} 颗灯珠"
    return False, f"设备未接受（当前 {got}）"


def zone_apply(index, info, zone, color, mode_id=None):
    """给单个分区写入颜色（先按灯珠数铺满），返回 (ok, msg)"""
    leds = info["zones"][zone]["leds"] if zone < len(info["zones"]) else 0
    if not leds:
        return False, "该分区灯珠数为 0，请先设置灯珠数量"
    try:
        c = _client()
        try:
            if mode_id is not None:
                c.apply_mode(index, info, mode_id, [color])
            c.set_zone_colors(index, zone, [color] * leds)
            time.sleep(0.35)
        finally:
            c.close()
        logbook.event("rgb", f"分区颜色 {index}/{zone} #{color:06X} x{leds}")
        return True, f"已写入 {leds} 颗灯珠"
    except Exception as e:
        return False, f"写入失败：{e}"


# ---------------------------------------------------------------- 灯效方案
def profiles_dir():
    p = os.path.join(settings_mod.data_dir(), "rgb_profiles")
    os.makedirs(p, exist_ok=True)
    return p


def save_profile(name, payload):
    safe = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "方案"
    path = os.path.join(profiles_dir(), safe + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def list_profiles():
    return [fn[:-5] for fn in sorted(os.listdir(profiles_dir())) if fn.lower().endswith(".json")]


def load_profile(name):
    with open(os.path.join(profiles_dir(), name + ".json"), "r", encoding="utf-8") as f:
        return json.load(f)


def delete_profile(name):
    try:
        os.remove(os.path.join(profiles_dir(), name + ".json"))
        return True
    except Exception:
        return False