"""GALAX GPU MASTER V2.0 入口"""
import os
import sys
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)


def _setup_dpi():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")


def main():
    # 版本查询（安装程序校验用，不创建窗口）
    if "--version" in sys.argv[1:]:
        from galax.version import APP_NAME, APP_VERSION, VERSION_DISPLAY
        print(f"{APP_NAME} V{APP_VERSION} ({VERSION_DISPLAY})")
        return 0

    _setup_dpi()
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox

    from galax.core import logbook, settings
    from galax.ui import theme, tray as tray_mod
    from galax.ui.main_window import MainWindow
    from galax.version import APP_NAME, VERSION_DISPLAY

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(VERSION_DISPLAY)
    app.setOrganizationName("GALAX")
    app.setQuitOnLastWindowClosed(False)

    args = sys.argv[1:]
    # 外观：system（默认，跟随 Windows 应用模式）/ dark / light
    appear = settings.get_settings().get("appearance", "system")
    if "--theme" in args:
        try:
            appear = args[args.index("--theme") + 1]
        except Exception:
            pass
    theme.apply(theme.resolve(appear))

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(theme.BG))
    pal.setColor(QPalette.ColorRole.Base, QColor(theme.CARD))
    pal.setColor(QPalette.ColorRole.Text, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(theme.ACCENT_DEEP))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(theme.HIGHLIGHT_TEXT))
    app.setPalette(pal)
    app.setStyleSheet(theme.qss())
    app.setWindowIcon(tray_mod.app_icon())

    # 单实例（自测/截图模式跳过，便于连续启动验证）
    headless = "--shot" in args or "--selftest" in args
    guard = None
    if not headless:
        guard = _single_instance()
        if guard is False:
            _activate_existing()
            return 0

    win = MainWindow()
    _clamp_to_screen(win)
    win.tray = tray_mod.Tray(win)

    # 系统切到浅色/深色时，若用户选择“跟随系统”，立即跟着换（无需重启）
    try:
        hints = app.styleHints()
        hints.colorSchemeChanged.connect(
            lambda *_: win.apply_appearance("system", notify=False)
            if win.cfg.get("appearance", "system") == "system" else None)
    except Exception:
        pass
    logbook.log(f"{VERSION_DISPLAY} 启动，管理员权限={__import__('galax.core.privilege', fromlist=['is_admin']).is_admin()}")

    if "--minimized" in args:
        win.hide()
    else:
        win.show()

    # 截图模式（自测用）：--shot <页面> <输出路径>
    if "--shot" in args:
        try:
            idx = args.index("--shot")
            page = args[idx + 1] if len(args) > idx + 1 else "home"
            out = args[idx + 2] if len(args) > idx + 2 else os.path.join(BASE, "shot.png")
            delay = 2500
            win.showMaximized()

            def snap():
                win.goto(page)
                win.showMaximized()
                win.raise_()
                QTimer.singleShot(1200, lambda: _grab(win, out, app, 1))
            QTimer.singleShot(delay, snap)
            QTimer.singleShot(delay + 16000, app.quit)      # 看门狗，避免卡住
        except Exception:
            traceback.print_exc()

    if "--selftest" in args:
        from galax.tests.selftest import run as run_selftest
        QTimer.singleShot(2500, lambda: run_selftest(win, app))

    return app.exec()


def _single_instance():
    """Win32 命名互斥量：进程退出即释放，不会像共享内存那样残留成“僵尸锁”。
    返回句柄表示我们是首个实例；返回 False 表示已有实例在运行。"""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        h = k32.CreateMutexW(None, False, "Global\\GALAX_GPU_MASTER_V2_SINGLE")
        if not h:
            return object()
        if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
            return False
        return h
    except Exception:
        return object()                          # 出问题就允许多开，不挡用户


def _activate_existing():
    """已有实例：把它的窗口提到前台，而不是弹“已经在运行”然后什么都不发生。"""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        u32.IsWindowVisible.argtypes = (wintypes.HWND,)
        u32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
        u32.SetForegroundWindow.argtypes = (wintypes.HWND,)
        k32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))

        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _cb(hwnd, _l):
            if not u32.IsWindowVisible(hwnd):
                return True
            buf = ctypes.create_unicode_buffer(512)
            u32.GetWindowTextW(hwnd, buf, 512)
            if buf.value.startswith("GALAX GPU MASTER"):
                found.append(hwnd)
            return True

        u32.EnumWindows(_cb, 0)
        for hwnd in found:
            u32.ShowWindow(hwnd, 9)             # SW_RESTORE
            u32.SetForegroundWindow(hwnd)
        return bool(found)
    except Exception:
        return False


def _clamp_to_screen(win):
    """窗口不得大于可用桌面，否则底部按钮会被屏幕切掉、变成“点不到”。"""
    try:
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        avail = scr.availableGeometry()
        w = min(1320, max(980, avail.width() - 40))
        h = min(860, max(660, avail.height() - 40))
        win.setMinimumSize(min(980, w), min(640, h))
        win.resize(w, h)
        win.move(avail.center().x() - w // 2, avail.center().y() - h // 2)
    except Exception:
        pass


def _grab(win, out, app, attempt=1):
    from PySide6.QtCore import QTimer
    if not win.isMaximized() or win.width() < 1800:
        if attempt <= 3:                              # 最大化未生效时重试
            win.showMaximized()
            return QTimer.singleShot(1000, lambda: _grab(win, out, app, attempt + 1))
    pm = win.grab()
    pm.save(out)
    print(f"saved {out} {pm.width()}x{pm.height()}")
    app.quit()


if __name__ == "__main__":
    def _excepthook(t, v, tb):
        txt = "".join(traceback.format_exception(t, v, tb))
        try:
            from galax.core import logbook
            logbook.log("未捕获异常：\n" + txt, "error")
        except Exception:
            pass
        print(txt)

    sys.excepthook = _excepthook
    try:
        sys.exit(main())
    except Exception:
        tb = traceback.format_exc()
        try:
            from galax.core import logbook
            logbook.log(tb, "error")
        except Exception:
            pass
        print(tb)
        raise