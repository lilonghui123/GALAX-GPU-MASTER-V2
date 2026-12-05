"""驱动管理页：官方更新检查、下载安装、签名校验、备份恢复、安装日志与诊断"""
import datetime
import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...core import driver, logbook, settings
from .. import theme, widgets
from ..dialogs import ProgressDialog, TextViewerDialog
from ..worker import Worker
from .base import BasePage


class DriverPage(BasePage):
    SUBTITLE = "驱动版本检测、NVIDIA 官方更新查询、安装包签名校验、驱动备份与恢复"

    def build(self):
        self.latest = None
        self._worker = None
        self.add(self._top_row())

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._backup_card(), 0, 0)
        grid.addWidget(self._diagnose_card(), 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.add(grid)

        self.add(self._log_card())
        self.layout_.addStretch(1)

    # ---------------------------------------------------------------- 顶部
    def _top_row(self):
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(self._current_card(), 0, 0)
        grid.addWidget(self._update_card(), 0, 1)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 3)
        return grid

    def _current_card(self):
        i = self.identity
        card = widgets.Card("当前驱动", "注册表 + NVML", "download")
        head = QHBoxLayout()
        head.setSpacing(8)
        ver = QLabel(f"NVIDIA {i.driver_nv or '--'}")
        f = ver.font()
        f.setFamily("Consolas")
        f.setPointSize(19)
        f.setBold(True)
        ver.setFont(f)
        ver.setStyleSheet(f"color:{theme.TEXT};")
        head.addWidget(ver)
        head.addWidget(widgets.Badge("已安装并运行", "ok"))
        head.addStretch(1)
        card.body.addLayout(head)

        for k, v in (("Windows 驱动版本", i.driver_win or "--"),
                     ("发布日期", i.driver_date or "--"),
                     ("驱动 INF", i.driver_inf or "--"),
                     ("提供商", i.driver_provider or "--"),
                     ("显卡", i.gpu_name)):
            card.add(widgets.KeyValueRow(k, v, mono=(k != "显卡")))
        card.body.addStretch(1)
        return card

    def _update_card(self):
        card = widgets.Card("官方更新检查", "来源：NVIDIA 官方驱动查询接口", "bell")
        row = QHBoxLayout()
        row.setSpacing(8)
        b_check = widgets.ActionButton("检查官方更新", "Primary", "refresh")
        b_check.clicked.connect(self.check_update)
        row.addWidget(b_check)
        b_site = widgets.ActionButton("打开官方驱动页", "Ghost", "folder")
        b_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(driver.OFFICIAL_NVIDIA)))
        row.addWidget(b_site)
        b_galax = widgets.ActionButton("影驰官网", "Ghost", "shield")
        b_galax.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(driver.OFFICIAL_GALAX)))
        row.addWidget(b_galax)
        row.addStretch(1)
        card.body.addLayout(row)

        self.update_status = QLabel("尚未检查。点击「检查官方更新」联网查询 NVIDIA 官方发布的最新驱动。")
        self.update_status.setWordWrap(True)
        self.update_status.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        card.add(self.update_status)

        self.latest_box = QWidget()
        vb = QVBoxLayout(self.latest_box)
        vb.setContentsMargins(0, 4, 0, 0)
        vb.setSpacing(6)
        self.kv_latest = widgets.KeyValueRow("最新版本", "--", mono=True)
        self.kv_date = widgets.KeyValueRow("发布日期", "--", mono=True)
        self.kv_size = widgets.KeyValueRow("安装包大小", "--", mono=True)
        self.kv_whql = widgets.KeyValueRow("认证", "--", mono=True)
        for w in (self.kv_latest, self.kv_date, self.kv_size, self.kv_whql):
            vb.addWidget(w)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.b_download = widgets.ActionButton("下载并安装", "Primary", "download")
        self.b_download.clicked.connect(self.download_and_install)
        self.b_download.setEnabled(False)
        row2.addWidget(self.b_download)
        self.b_details = widgets.ActionButton("查看发布说明", "Ghost", "folder")
        self.b_details.clicked.connect(self._open_details)
        self.b_details.setEnabled(False)
        row2.addWidget(self.b_details)
        row2.addStretch(1)
        vb.addLayout(row2)
        self.latest_box.hide()
        card.add(self.latest_box)
        card.body.addStretch(1)

        last = self.cfg.get("last_driver_check")
        if last:
            self.update_status.setText(f"上次检查时间：{last}")
        return card

    # ---------------------------------------------------------------- 检查更新
    def check_update(self):
        if self._worker and self._worker.isRunning():
            return
        self.update_status.setText("正在连接 NVIDIA 官方接口…")
        self.update_status.setStyleSheet(f"color:{theme.ACCENT}; font-size:12px;")
        self._worker = Worker(driver.check_update)
        self._worker.done.connect(self._on_update)
        self._worker.failed.connect(self._on_update_failed)
        self._worker.start()

    def _on_update(self, info):
        self.latest = info
        cur = self.identity.driver_nv
        cmp = driver.compare(info["version"], cur)
        note = ("有新版本可用" if cmp > 0 else
                "当前已是最新版本" if cmp == 0 else "当前驱动版本高于官方列表（可能是测试版）")
        kind = "ok" if cmp > 0 else "idle"
        self.update_status.setText(
            f"{note}：当前 {cur} → 官方 {info['version']}"
            f"（{'领先 ' + str(abs(cmp)) + ' 个版本' if cmp else '同版本'}）")
        self.update_status.setStyleSheet(
            f"color:{theme.OK if cmp > 0 else theme.MUTED}; font-size:12px;")
        self.kv_latest.set_value(info["version"])
        self.kv_date.set_value(info.get("date") or "--")
        self.kv_size.set_value(info.get("size") or "--")
        self.kv_whql.set_value("WHQL 正式版" if info.get("whql") else "非 WHQL")
        self.latest_box.show()
        self.b_download.setEnabled(cmp > 0)
        self.b_download.setText("下载并安装" if cmp > 0 else "已是最新，无需安装")
        self.b_details.setEnabled(bool(info.get("details")))
        logbook.event("driver", f"检查更新完成：官方 {info['version']}（当前 {cur}）")

    def _on_update_failed(self, msg):
        self.update_status.setText(f"检查失败：{msg}")
        self.update_status.setStyleSheet(f"color:{theme.DANGER}; font-size:12px;")
        self.latest_box.hide()
        self.toast("检查驱动更新失败", "danger")

    def _open_details(self):
        if self.latest and self.latest.get("details"):
            QDesktopServices.openUrl(QUrl(self.latest["details"]))

    # ---------------------------------------------------------------- 下载安装
    def download_and_install(self):
        info = self.latest
        if not info or not info.get("url"):
            return
        dl_dir = os.path.join(settings.data_dir(), "downloads")
        os.makedirs(dl_dir, exist_ok=True)
        dest = os.path.join(dl_dir, os.path.basename(info["url"].split("?")[0]))

        dlg = ProgressDialog(self.win, "下载 NVIDIA 官方驱动",
                             f"{info['version']}  ·  {info.get('size') or '大小未知'}")
        self._dlg = dlg

        def job(progress=None):
            return driver.download(info["url"], dest, progress=progress)

        self._dl_worker = Worker(job, wants_progress=True)
        self._dl_worker.progress.connect(dlg.set_progress)
        self._dl_worker.done.connect(lambda p: self._after_download(p, dlg, info))
        self._dl_worker.failed.connect(lambda m: self._download_failed(m, dlg))
        dlg.show()
        self._dl_worker.start()

    def _download_failed(self, msg, dlg):
        dlg.accept()
        driver.append_install_log(f"下载失败：{msg}")
        self.toast(f"下载失败：{msg}", "danger", 5000)

    def _after_download(self, path, dlg, info):
        dlg.accept()
        if getattr(dlg, "cancelled", False):
            self.toast("已取消下载", "info")
            return
        driver.append_install_log(f"下载完成：{path}")
        self.toast("下载完成，正在校验官方数字签名…", "info", 3000)
        ok, subj = driver.verify_signature(path)
        driver.append_install_log(f"签名校验：{'通过' if ok else '未通过'}（{subj}）")
        if not ok:
            QMessageBox.warning(
                self, "签名校验未通过",
                f"该安装包未通过 NVIDIA 官方签名校验：\n{subj}\n\n"
                "为安全起见，本软件不会启动非官方渠道的安装包。\n"
                "文件仍保留在：\n" + path)
            logbook.event("driver", "安装包签名校验未通过，已阻止安装", "warn", subj)
            return
        r = QMessageBox.question(
            self, "开始安装驱动",
            f"安装包签名校验通过：\n{subj[:120]}\n\n"
            f"版本：{info['version']}\n文件：{path}\n\n"
            "安装过程会短暂黑屏或闪烁，建议先保存工作。是否立即安装？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        ok2, msg = driver.install_package(path)
        self.toast(msg, "ok" if ok2 else "danger", 5000)
        self._reload_log()

    # ---------------------------------------------------------------- 备份
    def _backup_card(self):
        card = widgets.Card("驱动备份与恢复", "pnputil 官方导出；恢复需要管理员权限", "save")
        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("立即备份当前驱动", "Primary", "save")
        b1.clicked.connect(self.make_backup)
        row.addWidget(b1)
        b2 = widgets.ActionButton("打开备份目录", "Ghost", "folder")
        b2.clicked.connect(self._open_backup_dir)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)

        self.backup_table = QTableWidget(0, 3)
        self.backup_table.setHorizontalHeaderLabels(["备份时间", "驱动版本", "操作"])
        self.backup_table.verticalHeader().setVisible(False)
        self.backup_table.setShowGrid(False)
        self.backup_table.setFixedHeight(150)
        self.backup_table.setColumnWidth(0, 170)
        self.backup_table.setColumnWidth(1, 300)
        self.backup_table.setColumnWidth(2, 110)
        self.backup_table.horizontalHeader().setStretchLastSection(True)
        self.backup_table.setStyleSheet(f"""
            QTableWidget {{ background:transparent; border:none; color:{theme.TEXT_DIM};
                            font-size:12px; }}
            QHeaderView::section {{ background:transparent; color:{theme.MUTED}; border:none;
                            border-bottom:1px solid {theme.BORDER}; padding:6px; font-size:11px; }}
            QTableWidget::item {{ border-bottom:1px solid {theme.ROW_LINE}; padding:4px 6px; }}
        """)
        card.add(self.backup_table)
        self._reload_backups()
        return card

    def _reload_backups(self):
        items = driver.list_backups()
        self.backup_table.setRowCount(len(items))
        for r, info in enumerate(items):
            self.backup_table.setItem(r, 0, QTableWidgetItem(info.get("time") or "--"))
            ver = f"NVIDIA {info.get('driver_nv')}（{info.get('size_mb')} MB）"
            self.backup_table.setItem(r, 1, QTableWidgetItem(ver))
            btn = widgets.ActionButton("恢复", "Ghost", "refresh")
            btn.clicked.connect(lambda _=False, p=info.get("dir"): self._restore(p))
            self.backup_table.setCellWidget(r, 2, btn)
        if not items:
            self.backup_table.setRowCount(1)
            self.backup_table.setItem(0, 0, QTableWidgetItem("暂无备份"))
            self.backup_table.setSpan(0, 0, 1, 3)

    def make_backup(self):
        self.toast("正在导出驱动包，请稍候…", "info")
        self._bk_worker = Worker(driver.make_backup)
        self._bk_worker.done.connect(self._backup_done)
        self._bk_worker.failed.connect(lambda m: self.toast(f"备份失败：{m}", "danger", 5000))
        self._bk_worker.start()

    def _backup_done(self, result):
        ok, path, info = result
        if ok:
            self.toast(f"驱动已备份（{info.get('method')}）：{os.path.basename(path)}", "ok", 4000)
        else:
            self.toast("备份失败：未能导出驱动包，请检查权限", "danger", 5000)
        self._reload_backups()

    def _open_backup_dir(self):
        d = driver.backup_dir()
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def _restore(self, path):
        if not path:
            return
        r = QMessageBox.question(
            self, "恢复驱动",
            "将通过 pnputil 重新安装该备份中的驱动包。\n"
            "此操作需要管理员权限，且会在后台调用系统驱动安装流程。\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        self.toast("正在恢复驱动…", "info")
        w = Worker(driver.restore_backup, path)
        w.done.connect(lambda res: self._restore_done(*res))
        w.failed.connect(lambda m: self.toast(f"恢复失败：{m}", "danger", 5000))
        self._w_restore = w
        w.start()

    def _restore_done(self, ok, out):
        if ok:
            self.toast("驱动恢复命令已成功执行（可能需要重启）", "ok", 5000)
        else:
            TextViewerDialog(self.win, "驱动恢复输出", out,
                             "pnputil 返回非零退出码，常见原因：权限不足或备份中缺少 INF").exec()
        self._reload_log()

    # ---------------------------------------------------------------- 诊断
    def _diagnose_card(self):
        card = widgets.Card("安装诊断", "驱动层真实检查项，不伪造结果", "shield")
        self.diag_rows = {}
        for key, label in (("display", "显示适配器识别"), ("nvml", "NVML 管理库"),
                           ("nvapi", "NVAPI 接口"), ("inf", "驱动 INF 匹配"),
                           ("vbios", "VBIOS 读取"), ("perm", "安装/恢复权限")):
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 3, 0, 3)
            lay.setSpacing(8)
            ic = widgets.Icon("check", 13, theme.OK)
            lay.addWidget(ic)
            name = QLabel(label)
            name.setStyleSheet(f"color:{theme.TEXT_DIM}; font-size:12px;")
            name.setFixedWidth(110)
            lay.addWidget(name)
            val = QLabel("--")
            val.setWordWrap(True)
            val.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
            lay.addWidget(val, 1)
            card.add(row)
            self.diag_rows[key] = (ic, val)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("运行诊断", "Primary", "shield")
        b1.clicked.connect(self.run_diagnose)
        row.addWidget(b1)
        b2 = widgets.ActionButton("查看系统驱动事件", "Ghost", "disk")
        b2.clicked.connect(self._show_events)
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)
        self.run_diagnose()
        return card

    def run_diagnose(self):
        from ...core import privilege
        res = driver.diagnose()          # [(名称, 是否通过, 说明), ...]
        keys = ["display", "nvml", "nvapi", "inf", "vbios"]
        for key, (_, ok, detail) in zip(keys, res):
            ic, val = self.diag_rows[key]
            ic.set_icon("check" if ok else "warn", theme.OK if ok else theme.WARN)
            val.setText(detail)
        ic, val = self.diag_rows["perm"]
        admin = privilege.is_admin()
        ic.set_icon("check" if admin else "warn", theme.OK if admin else theme.WARN)
        val.setText("管理员权限：可执行驱动安装与恢复" if admin else
                    "标准权限：安装/恢复驱动会触发 UAC 提权")

        # 常见失败提示
        failed = [r[2] for r in res if not r[1]]
        if failed:
            self.toast("诊断发现异常项：" + failed[0][:40], "warn", 5000)

    def _show_events(self):
        events = driver.outstanding_driver_events(7)
        if not events:
            TextViewerDialog(self.win, "系统驱动事件",
                             "最近 7 天系统事件日志中未发现 nvlddmkm / 显示驱动错误记录。").exec()
            return
        lines = []
        for e in events:
            lines.append(f"{e.get('TimeCreated') or ''}  [{e.get('LevelDisplayName')}]  "
                         f"事件 {e.get('Id')}  {e.get('ProviderName')}")
            msg = (e.get("Message") or "").splitlines()
            if msg:
                lines.append("    " + msg[0][:200])
        TextViewerDialog(self.win, "系统驱动事件", "\n".join(lines),
                         "来自 Windows 系统事件日志（System）").exec()

    # ---------------------------------------------------------------- 日志
    def _log_card(self):
        card = widgets.Card("驱动安装日志", "记录下载、签名校验与安装启动的每一步", "disk")
        self.log_preview = QLabel("暂无记录")
        self.log_preview.setWordWrap(True)
        self.log_preview.setStyleSheet(
            f"color:{theme.MUTED}; font-size:11.5px; font-family:Consolas;")
        card.add(self.log_preview)
        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = widgets.ActionButton("查看完整日志", "Ghost", "disk")
        b1.clicked.connect(self._show_log)
        row.addWidget(b1)
        b2 = widgets.ActionButton("打开日志目录", "Ghost", "folder")
        b2.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(settings.logs_dir())))
        row.addWidget(b2)
        row.addStretch(1)
        card.body.addLayout(row)
        self._reload_log()
        return card

    def _reload_log(self):
        text = driver.read_install_log(6)
        self.log_preview.setText(text.strip() or "暂无记录")

    def _show_log(self):
        TextViewerDialog(self.win, "驱动安装日志", driver.read_install_log(400) or "暂无记录",
                         f"文件：{driver.driver_log_path()}").exec()

    # ---------------------------------------------------------------- 刷新
    def on_show(self):
        self._reload_backups()
