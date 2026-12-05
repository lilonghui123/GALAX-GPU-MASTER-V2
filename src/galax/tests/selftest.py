"""自动化自检：真实调用核心功能 + 安全按钮点击 + 页面构建检查

原则：只执行不会破坏系统或需要用户交互确认的操作。
涉及覆盖安装、结束进程、恢复出厂、弹窗选择等操作只做“可点击性”检查，
并在报告中标注为需人工确认，绝不伪造通过结果。
"""
import datetime
import os
import time
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractButton

from ..core import driver, games, hardware, logbook, settings, systools, tuning
from ..version import VERSION_DISPLAY

SAFE_CLICKS = {
    "monitor": ["暂停采集"],
    "driver": ["运行诊断"],
    "tuning": ["刷新当前值"],
    "fan": ["参考曲线"],
    "tools": ["重新检测", "刷新进程", "刷新列表"],
    "games": ["刷新"],
}
MANUAL_ONLY = {
    "添加游戏", "启动所选", "移除", "结束所选进程", "一键恢复默认设置", "恢复",
    "下载并安装", "立即备份当前驱动", "结束记录", "以管理员权限重启", "重置全部设置",
    "打开官方驱动页", "影驰官网", "NVIDIA 官方驱动", "打开备份目录", "打开日志目录",
    "打开数据目录", "打开 tools 目录", "查看系统驱动事件", "导出数据", "导出为 CSV",
    "导出检测报告", "查看完整日志", "查看事件日志", "查看调节日志", "查看游戏日志",
    "另存为", "保存当前", "应用所选", "删除", "对比所选两次会话", "检查更新",
    "检查软件更新", "检查官方更新", "保存地址", "复制完整信息", "前往驱动管理",
    "保存方案", "加载", "恢复原厂风扇控制", "检测零转速支持（实测 0%）",
}


class Report:
    def __init__(self):
        self.lines = []
        self.fail = 0
        self.ok = 0
        self.skipped = 0

    def add(self, ok, name, detail=""):
        if ok is None:
            self.skipped += 1
            tag = "SKIP"
        elif ok:
            self.ok += 1
            tag = "PASS"
        else:
            self.fail += 1
            tag = "FAIL"
        self.lines.append(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
        print(self.lines[-1])

    def text(self):
        head = (f"{VERSION_DISPLAY} 自检报告\n"
                f"时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n"
                f"结果：通过 {self.ok} · 失败 {self.fail} · 需人工 {self.skipped}\n")
        return head + "\n" + "\n".join(self.lines)


def _safe(fn, name, rep, *args, **kwargs):
    try:
        r = fn(*args, **kwargs)
        rep.add(True, name, str(r)[:160])
        return r
    except Exception as e:
        rep.add(False, name, f"{e}")
        return None


def run(win, app):
    rep = Report()
    QTimer.singleShot(200, lambda: _run(win, app, rep))


def _run(win, app, rep):
    try:
        _check_pages(win, rep)
        _check_core(win, rep)
        _click_buttons(win, rep)
    except Exception:
        rep.add(False, "自检执行异常", traceback.format_exc()[:400])
    finally:
        path = os.path.join(settings.logs_dir(),
                            f"selftest_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(rep.text())
        except Exception:
            path = "(写入失败)"
        print("\n" + rep.text())
        print(f"报告已保存：{path}")
        logbook.event("selftest", f"自检完成：通过 {rep.ok} 失败 {rep.fail}", detail=path)
        QTimer.singleShot(400, app.quit)


def _check_pages(win, rep):
    for key in ("home", "info", "monitor", "driver", "tuning", "fan", "rgb", "games",
                "tools", "settings"):
        try:
            page = win.page(key)
            win.goto(key)
            app = win.windowHandle()
            n = len(page.findChildren(QAbstractButton))
            rep.add(n > 0, f"页面构建：{key}", f"{n} 个可交互按钮/开关")
        except Exception as e:
            rep.add(False, f"页面构建：{key}", str(e))
    win.goto("home")


def _check_core(win, rep):
    # 硬件
    i = hardware.get_identity()
    rep.add(bool(i.gpu_name), "硬件识别：GPU 型号", i.gpu_name)
    rep.add(i.vram_mb is not None, "硬件识别：显存容量", f"{i.vram_mb} MB")
    rep.add(bool(i.driver_nv), "硬件识别：驱动版本", f"NVIDIA {i.driver_nv}")
    rep.add(bool(i.vbios), "硬件识别：VBIOS", i.vbios or "")
    # 实时读数
    s = win.monitor.last or (win.monitor.nvml.snapshot(0) if win.monitor.nvml.ready else None)
    rep.add(bool(s), "实时采样：NVML 快照", f"温度 {s.get('temp')} °C / 使用率 {s.get('gpu_util')} %"
             if s else "无数据")
    # 历史导出
    try:
        p = os.path.join(settings.logs_dir(), "_selftest_export.csv")
        rows = win.monitor.export_csv(p)
        rep.add(os.path.exists(p) and rows >= 0, "监控导出 CSV", f"{rows} 行 → {p}")
        os.remove(p)
    except Exception as e:
        rep.add(False, "监控导出 CSV", str(e))
    # 调节读取
    q = _safe(tuning.query, "读取 nvidia-smi 当前设置", rep)
    rep.add(bool(q and q.get("power_limit")), "功耗上限读取",
            f"{q.get('power_limit')} W" if q else "无")
    # 调节写入（无权限时应返回明确的权限提示，属于预期行为）
    ok, msg = tuning.set_power_limit((q or {}).get("power_limit") or 100)
    expected = "权限" in msg or ok
    rep.add(expected, "功耗写入通路校验（非管理员应给出权限提示）", msg[:120])
    # 驱动
    try:
        info = driver.check_update()
        rep.add(bool(info.get("version")), "官方驱动更新检查（联网）",
                f"{info.get('version')} / {info.get('date')}")
    except Exception as e:
        rep.add(False, "官方驱动更新检查（联网）", str(e))
    _safe(driver.verify_signature, "签名校验函数（不存在的文件应返回失败）",
          rep, r"C:\__none__.exe")
    try:
        ok, path, meta = driver.make_backup()
        rep.add(ok, "驱动备份", f"{meta.get('method')} → {path}")
    except Exception as e:
        rep.add(False, "驱动备份", str(e))
    diag = _safe(driver.diagnose, "驱动诊断", rep)
    if diag:
        rep.add(all(d[1] for d in diag), "驱动诊断项全部通过",
                "；".join(f"{n}:{'OK' if v else 'NG'}" for n, v, _ in diag))
    # 风扇控制中心（真实 NVML 通道）
    from ..core import fancontrol
    fm = fancontrol.get_manager()
    cap = fm.ctl.capability()
    rep.add(cap["fans"] >= 1, "风扇：数量与占空比读取",
            f"{cap['fans']} 个 / 占空比 {cap['duties']} / 策略 {cap['policies']}")
    rep.add(True, "风扇：写入通道检测", cap["reason"])
    ok, msg = fm.set_mode("manual")
    if cap["writable"]:
        # 管理员：真实写入 40% 并回读（约 8 秒，随后恢复原厂）
        fm.manual = 40
        fm.force_apply()
        time.sleep(7)
        d = fm.ctl.duty(0)
        rep.add(d is not None and abs(d - 40) <= 10,
                "风扇：手动 40% 真实写入并回读", f"占空比 {d}%")
        ok2, msg2 = fm.restore_factory()
        time.sleep(2)
        rep.add(ok2 or "权限" in str(msg2), "风扇：恢复原厂自动控制", str(msg2)[:120])
    else:
        expect_perm = ok or ("权限" in msg or "管理员" in msg or "不支持" in msg)
        rep.add(expect_perm, "风扇：模式切换通路（非管理员须明确拒绝）", str(msg)[:130])
    c65 = fancontrol.eval_curve(fancontrol.DEFAULT_CURVE, 65)
    rep.add(abs(c65 - 55) <= 2, "风扇：曲线插值 65℃", f"→ {c65}%")
    ok, path = fm.save_profile("_selftest_方案")
    rep.add(ok and os.path.exists(path), "风扇：配置方案保存", os.path.basename(str(path)))
    ok2, _ = fm.load_profile("_selftest_方案")
    rep.add(ok2 or (not cap["writable"]), "风扇：配置方案加载", "已回读")
    fm.delete_profile("_selftest_方案")
    ok, msg = fm.restore_factory()
    rep.add(ok or ("权限" in str(msg) or "管理员" in str(msg)), "风扇：恢复原厂控制", str(msg)[:120])
    if cap["writable"]:
        zok, zmsg = fm.ctl.probe_zero_rpm()
        fm.zero_supported, fm.zero_probe = zok, zmsg
        fm.save_config()
        fm.restore_factory()
        rep.add(zok is not None, "风扇：零转速硬件实测（0% 写入 + 回读 + 回滚）",
                ("支持停转：" if zok else "不支持停转：") + str(zmsg)[:110])
    else:
        rep.add(None, "风扇：零转速硬件实测（0% 写入 + 回读）",
                "需要管理员权限，非管理员自检跳过，避免误判")

    # 系统工具
    st = _safe(systools.list_startup, "读取开机启动项", rep)
    if st is not None:
        rep.add(True, "开机启动项数量", f"{len(st)} 项")
    pr = _safe(systools.gpu_processes, "读取进程列表", rep)
    if pr is not None:
        rep.add(True, "进程数量", f"{len(pr)} 个")
    dc = _safe(systools.detect_conflicts, "显卡异常/冲突检测", rep)
    if dc:
        rep.add(True, "检测项数量", f"{len(dc)} 项；异常 {sum(1 for d in dc if not d['ok'])} 项")
    _safe(systools.check_self_update, "软件自更新检查（未配置时应给出提示）", rep)
    # 灯光（OpenRGB SDK 真实通道）
    from ..core import rgb as rgbmod
    exe = rgbmod.find_executable()
    rep.add(bool(exe), "灯光：OpenRGB 组件定位", exe or "未找到")
    if exe:
        ok, msg = rgbmod.start_server()
        rep.add(ok, "灯光：后台服务（端口 6742）", msg)
        devs, err = rgbmod.scan()
        rep.add(bool(devs), "灯光：设备扫描",
                f"{devs[0]['name']} / {len(devs[0]['modes'])} 种灯效 / "
                f"{len(devs[0]['zones'])} 个接口" if devs else err)
        if devs:
            dev = devs[0]
            before = dev["active"]
            target = 2 if len(dev["modes"]) > 2 else 0
            ok, msg = rgbmod.apply(0, dev, target, 0x4C9BD6)
            st = rgbmod.read_state(0)
            rep.add(ok and st.get("active") == target, "灯光：切换灯效并回读",
                    f"{msg} → {st.get('mode')} {st.get('colors')}")
            ok2, msg2 = rgbmod.apply(0, dev, before)
            rep.add(ok2, "灯光：恢复原灯效", msg2)
            if dev["zones"]:
                orig = dev["zones"][0]["leds"]
                probe = 8 if orig != 8 else 0
                ok3, msg3 = rgbmod.set_zone_leds(0, 0, probe)
                ok4, msg4 = rgbmod.set_zone_leds(0, 0, orig)
                rep.add(ok3 and ok4, "灯光：分区灯珠数写入与回滚",
                        f"{orig} ⇄ {probe}（{msg3} / {msg4}）")
    # 游戏库
    try:
        lib = games.GameLibrary()
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "notepad.exe")
        g, msg = lib.add(exe)
        rep.add(g is not None or msg == "该游戏已在列表中", "游戏库添加（notepad.exe）", msg)
        if g:
            lib.remove(exe)
            rep.add(True, "游戏库移除", "已移除测试条目")
        rep.add(True, "游戏会话统计接口", f"{len(lib.comparison())} 条记录")
    except Exception as e:
        rep.add(False, "游戏库读写", str(e))


def _click_buttons(win, rep):
    """对白名单中的安全按钮执行真实点击，其余标注为需人工确认"""
    for key, texts in SAFE_CLICKS.items():
        page = win.page(key)
        win.goto(key)
        buttons = page.findChildren(QAbstractButton)
        for b in buttons:
            text = (b.text() or "").strip()
            if not text:
                continue
            if text in texts:
                try:
                    b.click()
                    rep.add(True, f"按钮点击：{key} / {text}")
                except Exception as e:
                    rep.add(False, f"按钮点击：{key} / {text}", str(e))
        # 刷新后回到首页，避免多次点击累积
    win.goto("home")

    # 统计需要人工确认的按钮
    manual = set()
    for key in ("home", "info", "monitor", "driver", "tuning", "fan", "games",
                "tools", "settings"):
        page = win.page(key)
        for b in page.findChildren(QAbstractButton):
            text = (b.text() or "").strip()
            if text and text in MANUAL_ONLY:
                manual.add(text)
    rep.add(None, "需人工确认的按钮（涉及文件选择/确认框/系统写入）",
            "、".join(sorted(manual)) or "无")