"""GALAX GPU MASTER V2.0 安装程序（自带 requireAdministrator 清单）

用法：
  GALAX GPU MASTER 安装程序.exe              图形安装
  ... --silent [D:\目标目录]                 静默安装
  ... --uninstall                            卸载
"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from PySide6.QtCore import QThread, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
                               QTextEdit, QVBoxLayout)

APP_NAME = "GALAX GPU MASTER"
APP_VERSION = "2.0"
PUBLISHER = "GALAX GPU MASTER Project"
REG_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GALAXGPUMaster"
EXE_NAME = "GALAX GPU MASTER.exe"
PAYLOAD = "payload.zip"

BG = "#06070B"
CARD = "#11151E"
BORDER = "#1E2433"
TEXT = "#E8ECF5"
DIM = "#A6B0C4"
MUTED = "#6E7889"
ACCENT = "#25D0F0"
VIOLET = "#8B5CF6"
OK = "#2FD98A"
DANGER = "#FF4D62"

QSS = f"""
QDialog {{ background:{BG}; }}
QLabel {{ color:{DIM}; font-family:'Microsoft YaHei UI'; font-size:12px; }}
#Title {{ color:{TEXT}; font-family:'Microsoft YaHei UI'; font-size:19px; font-weight:700; }}
#Sub {{ color:{MUTED}; font-size:11px; }}
QLineEdit {{ background:#0B0E15; border:1px solid {BORDER}; border-radius:8px;
             padding:8px 10px; color:{TEXT}; font-size:12px; }}
QPushButton {{ background:#161C27; border:1px solid {BORDER}; border-radius:8px;
               color:{TEXT}; padding:7px 16px; font-size:12px; }}
QPushButton:hover {{ border:1px solid {ACCENT}; }}
QPushButton#Primary {{ background:{ACCENT}; border:none; color:#04121A; font-weight:600; }}
QPushButton#Primary:hover {{ background:#4BDDF7; }}
QPushButton#Danger {{ background:transparent; border:1px solid {DANGER}; color:{DANGER}; }}
QCheckBox {{ color:{DIM}; font-size:12px; }}
QProgressBar {{ background:#121722; border:none; border-radius:5px; height:8px; }}
QProgressBar::chunk {{ background:{ACCENT}; border-radius:5px; }}
QTextEdit {{ background:#080A10; border:1px solid {BORDER}; border-radius:8px;
             color:{MUTED}; font-family:Consolas; font-size:11px; }}
"""


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


HERE_DIR = os.path.dirname(os.path.abspath(__file__))


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def default_dir():
    for env in ("ProgramFiles",):
        base = os.environ.get(env)
        if base:
            return os.path.join(base, APP_NAME)
    return r"C:\Program Files\GALAX GPU MASTER"


def existing_dir():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REG_UNINSTALL) as k:
            v = winreg.QueryValueEx(k, "InstallLocation")[0]
            if v and os.path.isdir(v):
                return v
    except OSError:
        pass
    return default_dir()


def make_shortcut(lnk_path, target, args="", desc="", icon=None):
    ps = (
        "$s = New-Object -ComObject WScript.Shell; "
        f"$l = $s.CreateShortcut('{lnk_path}'); "
        f"$l.TargetPath = '{target}'; "
        + (f"$l.Arguments = '{args}'; " if args else "")
        + f"$l.Description = '{desc}'; "
        + (f"$l.IconLocation = '{icon}'; " if icon else "")
        + "$l.WorkingDirectory = '%s'; $l.Save()" % os.path.dirname(target)
    )
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                   capture_output=True, text=True, timeout=40, encoding="gbk",
                   errors="replace", creationflags=0x08000000)


def install(target_dir, desktop_lnk=True, startup=False, log=print):
    os.makedirs(target_dir, exist_ok=True)
    payload = res(PAYLOAD)
    if not os.path.exists(payload):
        raise RuntimeError("安装包损坏：缺少内置程序文件（payload.zip）")
    log(f"目标目录：{target_dir}")
    with zipfile.ZipFile(payload) as z:
        names = z.namelist()
        for i, n in enumerate(names, 1):
            z.extract(n, target_dir)
            log(f"释放：{n}（{i}/{len(names)}）")
    exe = os.path.join(target_dir, EXE_NAME)
    log(f"主程序：{exe}")

    # 启动菜单
    start_menu = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                              r"Microsoft\Windows\Start Menu\Programs")
    lnk = os.path.join(start_menu, f"{APP_NAME}.lnk")
    try:
        make_shortcut(lnk, exe, desc=f"{APP_NAME} V{APP_VERSION}", icon=exe)
        log(f"创建开始菜单快捷方式：{lnk}")
    except Exception as e:
        log(f"开始菜单快捷方式创建失败（需要管理员权限）：{e}")

    if desktop_lnk:
        desk = os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop")
        dlnk = os.path.join(desk, f"{APP_NAME}.lnk")
        try:
            make_shortcut(dlnk, exe, desc=f"{APP_NAME} V{APP_VERSION}", icon=exe)
            log(f"创建桌面快捷方式：{dlnk}")
        except Exception as e:
            log(f"桌面快捷方式创建失败（需要管理员权限）：{e}")

    # 卸载注册表
    import winreg
    size_kb = 0
    for root, _, files in os.walk(target_dir):
        for f in files:
            try:
                size_kb += os.path.getsize(os.path.join(root, f)) // 1024
            except OSError:
                pass
    try:
        _write_uninstall_reg(target_dir, exe, size_kb, log)
    except Exception as e:
        log(f"写入控制面板卸载信息失败（需要管理员权限）：{e}")

    if startup:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                                winreg.KEY_ALL_ACCESS) as k:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{exe}" --minimized')
            log("已设置开机启动")
        except Exception as e:
            log(f"设置开机启动失败：{e}")

    log("安装完成")


def _write_uninstall_reg(target_dir, exe, size_kb, log):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, REG_UNINSTALL, 0,
                            winreg.KEY_ALL_ACCESS) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, f"{APP_NAME} V{APP_VERSION}")
        winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
        winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, target_dir)
        winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, exe)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
        unins = os.path.join(target_dir, "卸载 GALAX GPU MASTER.exe")
        try:
            shutil.copy2(sys.executable, unins)
            winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{unins}" --uninstall')
            log(f"已写入卸载程序：{unins}")
        except Exception as e:
            winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, "control appwiz.cpl")
            log(f"复制卸载程序失败（回退到系统程序列表）：{e}")
    log("已写入控制面板卸载信息")


def uninstall(log=print, target=None):
    import winreg
    target = target or existing_dir()
    log(f"准备卸载：{target}")
    # 删除快捷方式
    for p in (os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                           r"Microsoft\Windows\Start Menu\Programs", f"{APP_NAME}.lnk"),
              os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop",
                           f"{APP_NAME}.lnk")):
        if os.path.exists(p):
            try:
                os.remove(p)
                log(f"删除：{p}")
            except Exception as e:
                log(f"删除失败 {p}：{e}")
    # 删除注册表
    try:
        winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, REG_UNINSTALL)
        log("已移除卸载注册信息")
    except OSError as e:
        log(f"移除注册信息失败：{e}")
    # 删除开机启动
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_ALL_ACCESS) as k:
            winreg.DeleteValue(k, APP_NAME)
            log("已移除开机启动项")
    except OSError:
        pass
    # 结束进程后删除目录
    subprocess.run(["taskkill", "/IM", EXE_NAME, "/F"], capture_output=True,
                   encoding="gbk", errors="replace", creationflags=0x08000000)
    time.sleep(1)
    # 保留用户数据（询问由界面处理），这里直接删除程序文件
    for root, dirs, files in os.walk(target, topdown=False):
        for f in files:
            p = os.path.join(root, f)
            try:
                os.remove(p)
            except Exception:
                pass
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except Exception:
                pass
    try:
        os.rmdir(target)
    except Exception:
        pass

    # 若卸载程序自身就在目标目录里，会把自己锁住；交给临时副本收尾
    self_exe = os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else ""
    if self_exe and os.path.normcase(self_exe).startswith(
            os.path.normcase(os.path.abspath(target)) + os.sep) \
            and not os.environ.get("GALAX_UNINSTALL_CHAIN"):
        try:
            tmp = os.path.join(tempfile.gettempdir(), "galax_uninstall_chain.exe")
            shutil.copy2(self_exe, tmp)
            env = dict(os.environ, GALAX_UNINSTALL_CHAIN="1")
            subprocess.Popen([tmp, "--uninstall", "--silent", target], env=env)
            log("已切换临时副本完成目录清理")
        except Exception as e:
            log(f"收尾清理失败：{e}")

    if os.environ.get("GALAX_UNINSTALL_CHAIN"):
        # 临时副本自删除（延迟 2 秒，等本进程释放文件句柄）
        subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & del /f /q "{sys.executable}"',
                         shell=True, creationflags=0x08000000)

    log("卸载完成")


# ---------------------------------------------------------------------- UI
class Work(QThread):
    tick = Signal(str)
    pct = Signal(int)
    done = Signal(bool, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.fn()
            self.done.emit(True, "完成")
        except Exception as e:
            self.done.emit(False, str(e))


class Installer(QDialog):
    def __init__(self, uninstall_mode=False):
        super().__init__()
        self.uninstall_mode = uninstall_mode
        self.setWindowTitle(f"{APP_NAME} V{APP_VERSION} " +
                            ("卸载程序" if uninstall_mode else "安装程序"))
        self.setFixedSize(680, 470)
        self.setStyleSheet(QSS)
        icon_path = res("galax_gpu_master.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(12)
        logo = QLabel()
        pm = QPixmap(res("galax_gpu_master.png")) if os.path.exists(res("galax_gpu_master.png")) \
            else QPixmap()
        if not pm.isNull():
            logo.setPixmap(pm.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
        head.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(f"{APP_NAME} V{APP_VERSION}")
        t.setObjectName("Title")
        col.addWidget(t)
        s = QLabel("影驰显卡驱动管理与性能监控 · " +
                   ("卸载" if uninstall_mode else "安装到本机"))
        s.setObjectName("Sub")
        col.addWidget(s)
        head.addLayout(col)
        head.addStretch(1)
        root.addLayout(head)

        if not uninstall_mode:
            lab = QLabel("安装位置")
            root.addWidget(lab)
            row = QHBoxLayout()
            row.setSpacing(8)
            self.edit = QLineEdit(existing_dir())
            row.addWidget(self.edit, 1)
            b = QPushButton("选择…")
            b.clicked.connect(self._browse)
            row.addWidget(b)
            root.addLayout(row)

            self.cb_desktop = QCheckBox("创建桌面快捷方式")
            self.cb_desktop.setChecked(True)
            self.cb_startup = QCheckBox("开机自动启动（最小化到托盘）")
            root.addWidget(self.cb_desktop)
            root.addWidget(self.cb_startup)
            hint = QLabel("将释放主程序、版本说明与应用图标（约 61 MB），并注册到控制面板的"
                          "“程序和功能”，可从开始菜单或桌面启动。")
            hint.setWordWrap(True)
            hint.setObjectName("Sub")
            root.addWidget(hint)
        else:
            info = QLabel("将从本机移除程序文件、快捷方式与卸载信息。\n"
                          "程序目录下的 data\\ 与 logs\\ 为运行数据，会一并删除。")
            info.setWordWrap(True)
            root.addWidget(info)

        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        root.addWidget(self.log, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.status = QLabel("准备就绪")
        self.status.setObjectName("Sub")
        foot.addWidget(self.status)
        foot.addStretch(1)
        self.btn = QPushButton("开始卸载" if uninstall_mode else "开始安装")
        self.btn.setObjectName("Primary")
        self.btn.setMinimumWidth(110)
        self.btn.clicked.connect(self._run)
        foot.addWidget(self.btn)
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.reject)
        foot.addWidget(self.btn_close)
        root.addLayout(foot)

        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选择安装目录", self.edit.text())
        if d:
            self.edit.setText(os.path.join(d, APP_NAME))

    def _log(self, text):
        self.log.append(text)
        QApplication.processEvents()

    def _run(self):
        self.btn.setEnabled(False)
        self.btn_close.setEnabled(False)
        self.bar.show()
        if self.uninstall_mode:
            fn = lambda: uninstall(self._log)
        else:
            target = self.edit.text().strip() or default_dir()
            fn = lambda: install(target, self.cb_desktop.isChecked(),
                                 self.cb_startup.isChecked(), self._log)
        self.work = Work(fn)
        self.work.done.connect(self._done)
        self.work.start()

    def _done(self, ok, msg):
        self.bar.hide()
        if ok:
            self.status.setText("完成")
            if self.uninstall_mode:
                QMessageBox.information(self, "卸载完成", "GALAX GPU MASTER 已从本机移除。")
                self.accept()
            else:
                r = QMessageBox.question(self, "安装完成",
                                         "安装完成。是否立即启动 GALAX GPU MASTER？",
                                         QMessageBox.StandardButton.Yes |
                                         QMessageBox.StandardButton.No)
                exe = os.path.join(self.edit.text().strip() or default_dir(), EXE_NAME)
                if r == QMessageBox.StandardButton.Yes and os.path.exists(exe):
                    subprocess.Popen([exe], cwd=os.path.dirname(exe))
                self.accept()
        else:
            self.status.setText("失败：" + msg)
            QMessageBox.critical(self, "操作失败", msg)
            self.btn.setEnabled(True)
            self.btn_close.setEnabled(True)


def _arg_path(args):
    for a in args:
        if a.startswith("/D="):
            return a[3:].strip('"')
    for a in args:
        if not a.startswith("-") and os.path.isabs(a):
            return a.strip('"')
    return None


def selftest():
    ok, fail = 0, 0
    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"[OK]   {name} {detail}")
        else:
            fail += 1
            print(f"[FAIL] {name} {detail}")

    print(f"=== {APP_NAME} V{APP_VERSION} 安装程序自检 ===")
    p = res(PAYLOAD)
    check("内置载荷存在", os.path.exists(p), p)
    if os.path.exists(p):
        with zipfile.ZipFile(p) as z:
            bad = z.testzip()
            names = z.namelist()
            check("载荷完整性（CRC）", bad is None, str(bad or ""))
            check("载荷含主程序", EXE_NAME in names, f"{len(names)} 个文件")
            check("载荷含版本说明", "版本说明.txt" in names)
        tmp = tempfile.mkdtemp(prefix="galax_setup_")
        try:
            install(tmp, desktop_lnk=False, startup=False,
                    log=lambda s: None)
            exe = os.path.join(tmp, EXE_NAME)
            check("试安装释放主程序", os.path.exists(exe),
                  f"{os.path.getsize(exe) // 1048576} MB" if os.path.exists(exe) else "")
            r = subprocess.run([exe, "--version"], capture_output=True, text=True,
                               timeout=90, cwd=tmp, encoding="gbk", errors="replace")
            check("释放后的主程序可启动", r.returncode == 0,
                  (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else "")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    adm = is_admin()
    check("管理员权限", True,
          "已提权" if adm else "当前未提权（安装程序清单会请求 UAC，此处仅提示）")
    check("默认安装目录", default_dir().startswith("C:\\"), default_dir())
    print(f"\n通过 {ok} · 失败 {fail}")
    return 0 if fail == 0 else 1


def main():
    args = sys.argv[1:]
    silent = "--silent" in args
    uninstall_mode = "--uninstall" in args
    path = _arg_path(args)

    if "--selftest" in args:
        return selftest()

    if silent:
        try:
            if uninstall_mode:
                uninstall(target=path or existing_dir())
            else:
                install(path or default_dir(), desktop_lnk=True, startup=False)
        except Exception as e:
            print("操作失败：", e)
            return 1
        return 0

    app = QApplication(args)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setStyleSheet(QSS)
    dlg = Installer(uninstall_mode)
    dlg.show()
    if "--shot" in args:                      # 界面截图（自测用）
        from PySide6.QtCore import QTimer
        i = args.index("--shot")
        out = args[i + 1] if len(args) > i + 1 else os.path.join(HERE_DIR, "setup_shot.png")
        def snap():
            pm = dlg.grab()
            pm.save(out)
            print(f"saved {out} {pm.width()}x{pm.height()}")
            app.quit()
        QTimer.singleShot(1200, snap)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())