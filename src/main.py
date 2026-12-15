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
    server = None
    if not headless:
        # 已有实例：优先用本地套接字把它叫到前台（跨权限级别也能连通）
        if _notify_existing():
            return 0
        # 兜底：老版本实例没有套接字服务，直接按窗口标题找
        if _activate_existing():
            return 0
        # 两者都失败说明确实没人跑（或叫不醒），自己当首实例，绝不静默退出

    win = MainWindow()
    _clamp_to_screen(win)
    win.tray = tray_mod.Tray(win)
    if not headless:
        server = _serve(win)          # 首实例：监听“再点一次快捷方式”的唤醒请求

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


IPC_NAME = "GALAX_GPU_MASTER_V52_WAKE"


def _notify_existing(timeout=600):
    """已有实例在跑：通过本地套接字请它把窗口提到前台，成功返回 True。

    不用命名互斥量——非管理员进程创建 Global\\ 互斥量会直接 ERROR_ACCESS_DENIED，
    导致“单实例”从来没生效过；本地套接字不存在这个问题，也能穿过后台窗口限制。
    """
    try:
        from PySide6.QtNetwork import QLocalSocket
        s = QLocalSocket()
        s.connectToServer(IPC_NAME)
        if not s.waitForConnected(timeout):
            return False
        # 第一步：问出对方进程号。本进程是用户点快捷方式起的，手里握着“可以抢前台”的
        # 权限，但要转授给真正去提窗口的那个进程，否则它的 SetForegroundWindow 会被
        # Windows 静默拦掉，只剩下任务栏闪一闪（观感就是“点了没反应”）。
        s.write(b"HELLO\n")
        s.flush()
        s.waitForBytesWritten(timeout)
        s.waitForReadyRead(timeout)
        reply = bytes(s.readAll()).decode("utf-8", "ignore").strip()
        pid = 0
        if reply.startswith("PID "):
            try:
                pid = int(reply[4:].split()[0])
            except ValueError:
                pid = 0
        if pid:
            try:
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(ctypes.c_ulong(pid))
            except Exception:
                pass
        s.write(b"SHOW\n")
        s.flush()
        s.waitForBytesWritten(timeout)
        s.waitForReadyRead(timeout)
        s.disconnectFromServer()
        return True
    except Exception:
        return False


def _serve(win):
    """首实例：监听唤醒请求，收到 SHOW 就把窗口顶到前台（含托盘里藏着的窗口）。"""
    try:
        from PySide6.QtNetwork import QLocalServer
        from galax.core import logbook
        srv = QLocalServer(win)
        if not srv.listen(IPC_NAME):
            logbook.log("单实例监听失败，允许多开", "warning")
            return None

        def _handle(conn):
            try:
                buf = getattr(conn, "_buf", b"") + bytes(conn.readAll())
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    cmd = line.decode("utf-8", "ignore").strip()
                    if cmd.startswith("HELLO"):
                        # 先把进程号告诉对方，让它把“抢前台”的权限转授给我，
                        # 然后等它的 SHOW 再真正提窗口。
                        conn.write(f"PID {os.getpid()}\n".encode())
                        conn.flush()
                        continue
                    if cmd.startswith("SHOW"):
                        win.restore_to_front()
                        key = cmd[4:].strip()
                        if key and key in getattr(win, "_page_classes", {}):
                            win.goto(key)
                        logbook.log("收到唤醒请求：窗口已恢复到前台")
                        conn.write(b"OK\n")
                        conn.flush()
                conn._buf = buf
            except Exception as exc:
                logbook.log(f"唤醒处理异常：{exc}", "warning")

        def _on_new():
            while srv.hasPendingConnections():
                conn = srv.nextPendingConnection()

                def _pump(c=conn):
                    if c.bytesAvailable() > 0:
                        _handle(c)

                conn.readyRead.connect(_pump)
                conn.disconnected.connect(conn.deleteLater)
                _pump()          # 数据可能在连上信号之前就已经到了

        srv.newConnection.connect(_on_new)
        return srv
    except Exception as exc:
        logbook.log(f"单实例监听异常：{exc}", "warning")
        return None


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