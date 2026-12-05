"""驱动管理：版本比对、官方更新检查、数字签名校验、备份/恢复、安装日志"""
import datetime
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request

from . import hardware, logbook, settings

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

LOOKUP = ("https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/"
          "AjaxDriverService.php?func=DriverManualLookup&psid=133&pfid={pfid}"
          "&osID={osid}&languageCode=1033&isWHQL=1&dch=1&sort1=0&numberOfResults=3")

OFFICIAL_NVIDIA = "https://www.nvidia.cn/geforce/drivers/"
OFFICIAL_GALAX = "https://www.szgalaxy.com/"


def vtuple(v):
    """'621.47' -> (621, 47)；'32.0.16.2101' -> (32, 0, 16, 2101)"""
    if not v:
        return ()
    nums = re.findall(r"\d+", str(v))
    return tuple(int(n) for n in nums)


def compare(a, b):
    """返回 1 表示 a 新于 b，0 相同，-1 更旧（按段对齐比较）"""
    ta, tb = list(vtuple(a)), list(vtuple(b))
    while len(ta) < len(tb):
        ta.append(0)
    while len(tb) < len(ta):
        tb.append(0)
    if ta > tb:
        return 1
    if ta < tb:
        return -1
    return 0


def is_laptop():
    ident = hardware.get_identity()
    return "laptop" in (ident.gpu_name or "").lower() or "mobile" in (ident.gpu_name or "").lower()


def check_update(timeout=12):
    """查询 NVIDIA 官方驱动接口（真实联网）；失败时抛出明确原因"""
    pfid = 1004 if is_laptop() else 1001
    win10 = (os.environ.get("OS", "").lower() == "windows_nt")
    osid = 135 if _is_win11() else 57
    url = LOOKUP.format(pfid=pfid, osid=osid)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
    except Exception as e:
        raise RuntimeError(f"无法连接 NVIDIA 官方查询接口：{e}")

    m = re.search(r'"IDS"\s*:\s*\[(.*)\]', raw, re.S)
    body = m.group(1) if m else raw
    blocks = re.findall(r"\{[^{}]*\"downloadInfo\"[^{}]*\{.*?\}\s*\}", body, re.S)
    if not blocks:
        blocks = [body]
    results = []
    for b in blocks:
        def g(name):
            mm = re.search(r'"%s"\s*:\s*"([^"]*)"' % name, b)
            return urllib.parse.unquote(mm.group(1)) if mm else None
        ver = g("Version")
        if not ver:
            continue
        dl = g("DownloadURL")
        is_laptop_pkg = bool(dl and "notebook" in dl.lower())
        if is_laptop_pkg != is_laptop():
            continue        # 桌面卡不看笔记本包，反之亦然
        results.append({
            "version": ver,
            "date": g("ReleaseDateTime"),
            "url": dl,
            "size": g("DownloadURLFileSize"),
            "details": g("DetailsURL"),
            "os": g("OSName"),
            "whql": g("IsWHQL") == "1",
            "beta": g("IsBeta") == "1",
        })
    if not results:
        raise RuntimeError("官方接口返回结果中没有匹配当前显卡（桌面版）的驱动包")
    results.sort(key=lambda r: vtuple(r["version"]), reverse=True)
    settings.get_settings().set("last_driver_check", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    logbook.event("driver", f"检查驱动更新：官方最新 {results[0]['version']}")
    return results[0]


def _is_win11():
    try:
        return int(os.environ.get("OS_BUILD", "0")) >= 22000 or _build() >= 22000
    except Exception:
        return True


def _build():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            return int(winreg.QueryValueEx(k, "CurrentBuildNumber")[0])
    except Exception:
        return 22631


# ----------------------------------------------------------------- 签名
def verify_signature(path):
    """WinVerifyTrust 校验安装包数字签名，并确认签名者为 NVIDIA"""
    if not os.path.exists(path):
        return False, "文件不存在"
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath '%s'; "
          "Write-Output ($s.Status.ToString() + '|' + $s.SignerCertificate.Subject)"
          % path.replace("'", "''"))
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=40,
                           creationflags=0x08000000, encoding="utf-8", errors="ignore")
        out = (p.stdout or "").strip()
        status, _, subject = out.partition("|")
        status = status.strip()
        if status.lower() != "valid":
            return False, f"数字签名无效（{status or '未知'}）"
        if "nvidia" not in subject.lower():
            return False, f"签名者不是 NVIDIA：{subject[:80]}"
        return True, subject.strip()
    except Exception as e:
        return False, f"签名校验失败：{e}"


# ----------------------------------------------------------------- 备份
def backup_dir():
    return os.path.join(settings.backups_dir(), "driver")


def make_backup():
    """pnputil 导出当前显示驱动包（官方方式），失败时退化为文件复制"""
    target = os.path.join(backup_dir(),
                          datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(target, exist_ok=True)
    ident = hardware.get_identity()
    inf = ident.driver_inf
    info = {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "driver_nv": ident.driver_nv,
        "driver_win": ident.driver_win,
        "driver_date": ident.driver_date,
        "inf": inf,
        "gpu": ident.gpu_name,
        "method": None,
        "files": [],
    }
    ok_pnp = False
    if inf:
        p = subprocess.run(["pnputil", "/export-driver", inf, target],
                           capture_output=True, text=True, timeout=90,
                           creationflags=0x08000000, encoding="utf-8", errors="ignore")
        ok_pnp = p.returncode == 0
        info["method"] = "pnputil" if ok_pnp else None
        info["pnp_output"] = ((p.stdout or "") + (p.stderr or "")).strip()[:800]

    if not ok_pnp:
        # 退化：复制已签名的驱动核心文件（不修改、不替换系统文件）
        files = [r"System32\drivers\nvlddmkm.sys", r"System32\nvapi64.dll",
                 r"System32\nvml.dll", r"System32\nvidia-smi.exe"]
        root = os.environ.get("SystemRoot", r"C:\Windows")
        sub = os.path.join(target, "files")
        os.makedirs(sub, exist_ok=True)
        for rel in files:
            src = os.path.join(root, rel)
            if os.path.exists(src):
                try:
                    dst = os.path.join(sub, os.path.basename(src))
                    shutil.copy2(src, dst)
                    info["files"].append(os.path.basename(src))
                except Exception as e:
                    logbook.log(f"备份文件失败 {src}: {e}", "warning")
        info["method"] = "filecopy" if info["files"] else None

    with open(os.path.join(target, "backup.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)

    ok = info["method"] is not None
    logbook.event("driver", f"驱动备份{'成功' if ok else '失败'}",
                  "info" if ok else "error",
                  f"位置：{target}；方式：{info['method']}")
    return ok, target, info


def list_backups():
    root = backup_dir()
    out = []
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root), reverse=True):
        d = os.path.join(root, name)
        meta = os.path.join(d, "backup.json")
        if os.path.isdir(d) and os.path.exists(meta):
            try:
                with open(meta, "r", encoding="utf-8") as f:
                    info = json.load(f)
            except Exception:
                info = {}
            size = 0
            for r, _, fs in os.walk(d):
                for fn in fs:
                    try:
                        size += os.path.getsize(os.path.join(r, fn))
                    except OSError:
                        pass
            info["dir"] = d
            info["size_mb"] = round(size / 1048576, 2)
            out.append(info)
    return out


def restore_backup(path):
    """恢复驱动包（需管理员）：pnputil 重新安装 INF"""
    p = subprocess.run(["pnputil", "/add-driver", os.path.join(path, "*.inf"), "/install"],
                       capture_output=True, text=True, timeout=180,
                       creationflags=0x08000000, encoding="utf-8", errors="ignore")
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    ok = p.returncode == 0
    logbook.event("driver", f"驱动恢复{'成功' if ok else '失败'}",
                  "info" if ok else "error", out[:400])
    return ok, out


# ----------------------------------------------------------------- 安装
def driver_log_path():
    return os.path.join(settings.logs_dir(), "driver_install.log")


def append_install_log(text):
    try:
        with open(driver_log_path(), "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")
    except Exception:
        pass


def read_install_log(limit=200):
    p = driver_log_path()
    if not os.path.exists(p):
        return ""
    try:
        with open(p, "r", encoding="utf-8", errors="ignore") as f:
            return "".join(f.readlines()[-limit:])
    except Exception:
        return ""


def download(url, dest, progress=None, timeout=60):
    """真实下载官方安装包，返回保存路径"""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(int(done * 100 / total), done, total)
    return dest


def install_package(path, silent=True):
    """以管理员权限运行官方安装包（不做任何文件替换/修改）"""
    if silent:
        args = "-s -noreboot"
    else:
        args = ""
    append_install_log(f"开始安装：{path} 参数：{args or '(向导模式)'}")
    try:
        import ctypes
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", path, args, None, 1)
        ok = rc > 32
        append_install_log(f"启动安装程序返回：{rc}（{'已启动' if ok else '被取消或失败'}）")
        logbook.event("driver", f"启动驱动安装{'成功' if ok else '失败'}", "info" if ok else "warn",
                      path)
        return ok, ("安装程序已启动，请按提示完成安装（安装过程会短暂黑屏）。"
                    if ok else "安装程序启动被取消或失败（需要管理员权限）")
    except Exception as e:
        append_install_log(f"异常：{e}")
        return False, f"启动安装失败：{e}"


# ----------------------------------------------------------------- 诊断
def diagnose():
    """驱动层常见异常自检（真实检查项）"""
    ident = hardware.get_identity()
    out = []

    ctrl = ident.ctrl or {}
    out.append(("显示适配器识别", bool(ctrl.get("name")),
                ctrl.get("name") or "未通过 WMI 读取到 NVIDIA 显示适配器"))
    out.append(("NVML 管理库", ident.nvml.ready, ident.nvml.error or "nvml.dll 正常加载"))
    out.append(("NVAPI 接口", ident.nvapi.ok, ident.nvapi.error or
                f"接口版本 {getattr(ident.nvapi, 'iface', '--')}"))
    out.append(("驱动 INF 匹配", bool(ident.driver_inf),
                f"{ident.driver_inf or '未知'} / {ident.driver_win or '--'}"))
    out.append(("VBIOS 读取", bool(ident.vbios), ident.vbios or "未读取到 VBIOS 版本"))
    return out


def outstanding_driver_events(days=7):
    """读取系统事件日志中的显示驱动错误（TDR / nvlddmkm）"""
    ps = (f"Get-WinEvent -FilterHashtable @{{LogName='System'; StartTime=(Get-Date).AddDays(-{days})}} "
          "-MaxEvents 400 -ErrorAction SilentlyContinue | "
          "Where-Object { $_.ProviderName -match 'nvlddmkm|Display|nvlddmkm' -or $_.Message -match 'nvlddmkm' } | "
          "Select-Object -First 20 TimeCreated,Id,ProviderName,LevelDisplayName,Message | "
          "ConvertTo-Json -Compress -Depth 3")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=45,
                           creationflags=0x08000000, encoding="utf-8", errors="ignore")
        raw = (p.stdout or "").strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return data
    except Exception:
        return []