# GALAX GPU MASTER V5.4

影驰显卡驱动管理与性能监控工具，Windows 桌面程序（Python 3.13 + PySide6）。
监控数据全部来自 NVIDIA 官方 NVML / NVAPI / nvidia-smi、Windows PDH 与系统接口；
风扇与功耗调节走 NVAPI / NVML 官方通道；主板 ARGB 走 [OpenRGB](https://openrgb.org/) 服务的 SDK 协议；
CPU 风扇与温度走 LibreHardwareMonitor（.NET 8）。

> 非官方项目，由个人开发，与影驰（GALAX）、NVIDIA 无隶属或授权关系。软件不改显卡 BIOS、不替换驱动文件。

[English version below](#english)

---

## 一、功能（12 个导航入口）

| 页面 | 内容 |
| --- | --- |
| 首页 | 显卡身份、温度/占用/频率/功耗/风扇、实时曲线、本次运行统计 |
| 显卡信息 | 型号、VBIOS、PCIe 链路、显存、驱动版本、子系统 ID 等只读信息 |
| 性能监控 | 多指标历史曲线、采样间隔与保留点数、CSV 导出 |
| 驱动管理 | 当前驱动诊断、官方版本比对、驱动备份与还原、系统驱动事件 |
| 超频调节 | 功耗上限 / 温度上限 / 核心与显存偏移，支持保存与恢复默认 |
| 风扇控制 | 七种模式（自动/静音/性能/全速/手动/自定义曲线/零转速）、可拖拽曲线、过温保护、方案保存 |
| CPU 风扇 | 主板风扇与温度传感器（LibreHardwareMonitor），手动 PWM 与曲线，写后回读校验 |
| 灯光控制 | 主板 ARGB：19 种灯效、颜色直写、三个接口灯珠数与分区上色、灯效方案 |
| 游戏管理 | 游戏库、启动与运行时长记录、会话导出 |
| 系统工具 | 显卡异常/驱动冲突检测、开机启动管理、后台进程、事件日志、检测报告导出 |
| 设置中心 | 外观（跟随系统 / 深色 / 浅色 / 甘城猫猫）、采样、托盘行为、日志保留、更新源 |
| APP MONITOR | 实时监控、APP 排行、应用详情、使用统计、异常报警、进程管理、监控设置（7 页） |

### 启动与单实例

- 文件夹版冷启动到出窗口约 2.2 秒；运行中再点桌面快捷方式约 0.6 秒把窗口顶回前台，不会多开实例。
- 唤醒走本地命名套接字（`GALAX_GPU_MASTER_V52_WAKE`）+ 两段式握手：新进程先问出在跑实例的 PID，
  用 `AllowSetForegroundWindow` 把抢前台权限转授过去，再请它提窗口；另加一次 TOPMOST 翻转兜底，
  任务栏闪烁是最后一道保险。

### 性能（V5.4 修复的卡顿）

| 项目 | 改前 | 改后 |
| --- | --- | --- |
| 点「系统工具」到界面可用 | 4–9 秒 | 43 毫秒 |
| 界面最长停顿（进程表阶段） | 1500 毫秒 | 40 毫秒级 |
| 进程列表读取 | 1.3–1.7 秒 | 0.7 秒（后台，不挡界面） |
| 点「设置中心」 | 56 毫秒 | 27 毫秒 |

检测与进程表都跑在后台线程，结果到了自动填表；检测结果带缓存，切走再切回不重扫。

### 风扇控制中心

- 七种模式，曲线任意拖点（至少 3 点），带滞回与写入间隔，避免频繁抖动。
- 过温阈值触发强制全速，负载过高自动加码，失败立即回落到驱动自动策略；方案存 JSON，可开机自动加载。
- **写入需要管理员权限**；标准权限下只读监控，界面会明确标注“需要管理员权限”，不会假装写入成功。
- 本机实测（RTX 5060）：静音 30%、性能 65%、全速 97%、手动 40%→41%、自定义 65℃→52%、过温 90℃→97%，恢复原厂 policy 正常。
- 已知硬件限制：该卡不提供 RPM 传感器（NVML 返回 25），界面显示“无传感器”；零转速 0% 写入被接受但回读 34–48%，判定为不支持，按钮置灰。

### CPU 风扇（GALAX CPU FAN MASTER）

- 通道是 LibreHardwareMonitor 的 .NET 8 库（`src/galax/native/lhm/`），只读传感器与可写 Control 都做回读校验。
- 主板风扇按通道列出手动 PWM 范围（本机 ASUS PRIME B550M-K：40%–100%），写入后立即回读，不一致直接报失败。
- 需要管理员权限；`pythonnet` 载入失败时页面会说明缺哪个 DLL，不会给出假的可调滑条。

### 灯光控制（RGB）

- 通道是 OpenRGB 的 SDK：程序自己实现客户端（`core/sdk.py`，16 字节 `ORGB` 包头），不引入其 GPLv3 Python 绑定。
- 灯效模式表、当前模式、颜色、每个 ARGB 接口的灯珠数全部读自设备；写入后立即回读，回读不一致直接报失败。
- 本机实测：ASUS PRIME B550M-K ARGB，19 种灯效、3 个 Addressable RGB Header（0–500 颗），
  切 Direct→Breathing 回读 `active_mode=3`、颜色 `#E48AA8`，分区灯珠数 12 ⇄ 8 写入回读一致。
- 限制如实写明：该主板灯控没有亮度通道，所以没有亮度滑条；接口当前 0 颗灯珠（未接灯带），
  接上灯带后填灯珠数才能逐颗上色；停止服务后主板会回落自身默认灯效。
- 打包版把 OpenRGB 放在 `tools/OpenRGB/`（约 35 MB）随包分发，页面点「启动服务」即拉起。

### 外观

- 四档：跟随系统 / 深色 / 浅色 / 甘城猫猫（壁纸取色的浅色皮肤）。
- “跟随系统”会监听 Windows 的浅色/深色切换，切换后立即换肤，不需要重启。

---

## 二、下载

- 文件夹版（推荐，zip 81 MB，解压即用，含 `tools/OpenRGB`，冷启动约 2.2 s）：
  [GALAX-GPU-MASTER-V5.4-Folder.zip](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/download/v5.4.0/GALAX-GPU-MASTER-V5.4-Folder.zip)
- 便携版（单文件 64 MB，不用解压但每次启动要解包，约 3.9~4.4 s）：
  [GALAX-GPU-MASTER-V5.4-Portable.exe](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/download/v5.4.0/GALAX-GPU-MASTER-V5.4-Portable.exe)
- 全部版本：[Releases](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases)
- 版本说明：[版本说明.txt](版本说明.txt)

两个包都不含 `data/` 与 `logs/`，首次运行会自己生成；文件夹版解压后直接双击 `GALAX GPU MASTER.exe`。

仓库不含编译产物与第三方二进制（OpenRGB、LibreHardwareMonitor DLL），需要时本地构建或到 Release 下载。

---

## 三、版本记录

旧版本一律保留，不覆盖、不删除。

| 版本 | 构建 | 主要变化 |
| --- | --- | --- |
| v5.4 | 5.4.0.0101 | 修复「系统工具」页 4–9 秒卡顿（检测与进程表改进程/后台）、进程枚举改用 tasklist、便携模式探测加缓存；修复第二次点快捷方式窗口不冒头（前台权限转授） |
| v5.3 | 5.3.0.0101 | 删除「远程控制」页与中继模块；恢复「灯光控制」页（OpenRGB SDK 真机读写） |
| v5.2 | 5.2.0.0101 | 单实例改本地套接字唤醒；启动提速（PDH 初始化下沉、WMI 信息签名缓存、改文件夹版打包） |
| v5.1 | 5.1.0.0101 | 新增 APP MONITOR 资源监控中心（7 页，PDH + Win32 进程采集） |
| v5.0 | 5.0.0.0101 | 新增远程控制（手机端配对、遥测中继），后于 v5.3 移除 |
| v2.4 | 2.4.0.1226 | 新增 CPU FAN 控制中心（LibreHardwareMonitor 通道） |
| v2.2 | 2.2.0.1224 | 新增主板 ARGB 灯光（OpenRGB SDK 客户端） |
| v2.0 | 2.0.0.1221 | 内核重写为十页界面；新增浅色模式并跟随系统；修复界面与托盘开关点击无效 |

---

## 四、截图

深色：

![首页](screenshots/shot_home.png)
![性能监控](screenshots/shot_monitor.png)
![风扇控制](screenshots/shot_fan.png)
![系统工具](screenshots/shot_tools.png)

V5.4 首页导航与系统工具页（检测与进程表已改为后台加载）：

![V5.4 首页](screenshots/v54_home.png)
![V5.4 系统工具](screenshots/v54_tools.png)

灯光控制：

![灯光控制](screenshots/v54_rgb.png)
![猫猫主题灯光页](screenshots/rgb_gcmm.png)
![浅色灯光页](screenshots/rgb_light.png)

浅色与猫猫皮肤：

![浅色首页](screenshots/light_home.png)
![猫猫主题首页](screenshots/gcmm_home.png)

其余页面见 `screenshots/`。

---

## 五、运行

需要 Windows 10 1809+ / Windows 11（x64）、NVIDIA 显卡、Python 3.10+。

```
pip install -r requirements.txt
python src/main.py
```

CPU 风扇页与打包需要 `pythonnet`（.NET 8 运行时）与 `src/galax/native/lhm/` 下的三个 DLL；
仓库不收录这些第三方二进制，请从 [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases)
下载 Release，把 `LibreHardwareMonitorLib.dll`、`HidSharp.dll`、`System.Management.dll` 放到 `src/galax/native/lhm/`。

灯光页需要 OpenRGB 服务与 `OpenRGB.exe`：从 [OpenRGB Release](https://openrgb.org/) 下载 Windows 版，
解压后把整个 `OpenRGB` 目录放到 `<程序目录>/tools/OpenRGB/`（源码模式可直接放 `src/data/tools/OpenRGB/`）。

命令行参数：

```
python src/main.py --shot <页面> <输出png>   # 离屏截图，页面如 home/fan/rgb/tools/settings
python src/main.py --selftest               # 自检（本机 51 项），报告写 src/logs/selftest_*.txt
python src/main.py --theme light|dark|system # 指定本次启动的外观
python src/main.py --minimized              # 启动后最小化到托盘
python src/main.py --version                # 打印版本号
```

风扇写入、驱动备份、CPU 风扇写入需要管理员权限，建议以管理员身份运行。

---

## 六、构建

安装依赖：`pip install pyinstaller`（其余同 requirements.txt）。

文件夹版（推荐，启动最快）：

```
python -m PyInstaller --noconfirm --windowed --name "GALAX GPU MASTER" ^
  --icon "app\galax_gpu_master.ico" ^
  --add-data "app\galax_gpu_master.png;." --add-data "app\galax_gpu_master.ico;." ^
  --add-data "app\gcmm_wallpaper.jpg;." ^
  --add-data "src\galax\native\lhm\LibreHardwareMonitorLib.dll;native/lhm" ^
  --add-data "src\galax\native\lhm\HidSharp.dll;native/lhm" ^
  --add-data "src\galax\native\lhm\System.Management.dll;native/lhm" ^
  src\main.py
```

便携版：把上面换成 `--onefile` 即可。两种形态构建后都要把 OpenRGB 目录复制到产物的 `tools\OpenRGB\`
（`tools` 不进包，避免单文件体积和解包时间再涨）。

---

## 七、目录结构

```
src/
  main.py                 入口：单实例握手、主题初始化、截图与自检模式
  galax/
    core/                 NVML/NVAPI 采集、风扇、CPU 风扇、灯光、驱动、设置、日志、APP 监控
    native/lhm/           LibreHardwareMonitor 依赖 DLL（需自行下载）
    ui/                   主题、主窗口、控件库、页面（12 个入口）
    tests/                自检用例（51 项）
  devtools/               开发期调试脚本
screenshots/              界面截图
版本说明.txt              逐版本功能与修正记录
升级方案说明.md            能力矩阵与实现说明
```

---

## 八、关于数据真实性

界面上每一项数字都来自真实接口：NVML 采集、nvidia-smi 查询、PDH 计数器、注册表与系统事件日志。
能力不足时显示“不可用 / 需要管理员权限 / 无传感器”，不做假数据、不做假按钮。

## 许可

未附开源许可，保留所有权利。如需引用或分发请先联系作者。

<a id="english"></a>
# English

GALAX GPU MASTER is a Windows desktop tool for NVIDIA graphics-card driver management and performance monitoring
(Python 3.13 + PySide6). Every metric comes from real interfaces: NVML / NVAPI / nvidia-smi, Windows PDH and
system APIs; fan and power-limit writes use official NVAPI / NVML channels; motherboard ARGB is driven through the
[OpenRGB](https://openrgb.org/) SDK protocol; CPU fans and temperatures use LibreHardwareMonitor (.NET 8).

> Unofficial project, developed independently. Not affiliated with or endorsed by GALAX or NVIDIA.
> The tool never flashes the GPU BIOS and never replaces driver files.

## Features (12 navigation entries)

| Page | Content |
| --- | --- |
| Home | GPU identity, temperature / utilisation / clocks / power / fan, live curves, session stats |
| GPU Info | Model, VBIOS, PCIe link, VRAM, driver version, subsystem ID (read-only) |
| Monitor | Multi-metric history, sample interval and buffer size, CSV export |
| Driver | Driver diagnostics, comparison with the official version, backup and restore, driver events |
| Tuning | Power limit, thermal limit, core and memory offsets, save and restore defaults |
| Fan | Seven modes (auto / quiet / performance / full / manual / custom curve / zero-RPM), draggable curve, over-temperature protection, saved profiles |
| CPU Fan | Motherboard fans and temperature sensors via LibreHardwareMonitor, manual PWM and curves, read-back verification |
| RGB | Motherboard ARGB: 19 effects, direct colour writes, per-header LED counts and per-zone colours, saved effects |
| Games | Game library, play-time tracking, session export |
| System Tools | GPU fault / driver-conflict checks, startup entries, background processes, event log, report export |
| Settings | Appearance (follow system / dark / light / “Kancolle cat” wallpaper skin), sampling, tray behaviour, log retention, update source |
| APP MONITOR | Live monitor, app ranking, app detail, usage stats, alerts, process manager, monitor settings (7 pages) |

## Startup and single instance

- Folder build reaches its window in about 2.2 s cold; clicking the desktop shortcut again brings the running
  window forward in about 0.6 s and never opens a second instance.
- Waking uses a local named socket plus a two-step handshake: the new process asks the running instance for its PID,
  hands its “set foreground” right over with `AllowSetForegroundWindow`, then asks it to raise the window.
  A TOPMOST flip and a taskbar flash act as fallbacks.

## Performance (what V5.4 fixed)

| Item | Before | After |
| --- | --- | --- |
| “System Tools” page usable | 4–9 s | 43 ms |
| Longest UI stall (process list) | 1500 ms | ~40 ms |
| Process list read | 1.3–1.7 s | 0.7 s (background) |
| “Settings” page open | 56 ms | 27 ms |

Both the conflict check and the process list now run on worker threads and fill the page when ready; the check
result is cached so switching pages back and forth does not rescan.

## Honest limitations

- Fan / CPU-fan writes require administrator rights; without them the UI stays read-only and says so.
- This RTX 5060 exposes no RPM sensor (NVML returns 25), so the UI shows “no sensor” instead of a fake value.
- Zero-RPM 0 % writes are accepted by the driver but read back 34–48 %, so the button is disabled as unsupported.
- The ASUS PRIME B550M-K ARGB controller has no brightness channel, therefore no brightness slider.
- ARGB headers report 0 LEDs until a strip is attached; LED counts must be set before per-LED colours work.
- Stopping the OpenRGB service makes the motherboard fall back to its own default lighting (hardware limitation).
- Packaged builds ship OpenRGB in `tools/OpenRGB/` (~35 MB); the repository itself contains no third-party binaries.

## Appearance

Four options: follow system / dark / light / “Kancolle cat” wallpaper skin. The “follow system” mode listens for
Windows light–dark switches and repaints immediately, no restart needed.

## Download

Pick a build from [Releases](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases):

- **Folder build (recommended)** — [GALAX-GPU-MASTER-V5.4-Folder.zip](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/download/v5.4.0/GALAX-GPU-MASTER-V5.4-Folder.zip)
  (81 MB zip, unzip and run `GALAX GPU MASTER.exe`, includes `tools/OpenRGB`, about 2.2 s to the window).
- **Portable** — [GALAX-GPU-MASTER-V5.4-Portable.exe](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/download/v5.4.0/GALAX-GPU-MASTER-V5.4-Portable.exe)
  (64 MB single file; unpacks on every start, about 3.9–4.4 s).

Neither archive ships `data/` or `logs/` — the app creates them on first run.
Changelog: [版本说明.txt](版本说明.txt).

## Run from source

Windows 10 1809+ / 11 (x64), an NVIDIA GPU, Python 3.10+.

```
pip install -r requirements.txt
python src/main.py
```

The CPU-fan page and packaging need `pythonnet` (.NET 8) and three DLLs in `src/galax/native/lhm/`
(`LibreHardwareMonitorLib.dll`, `HidSharp.dll`, `System.Management.dll`), available from the
[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases) release.

The lighting page needs OpenRGB: put the unpacked `OpenRGB` directory at `<app dir>/tools/OpenRGB/`
(or `src/data/tools/OpenRGB/` when running from source).

CLI flags: `--shot <page> <png>`, `--selftest` (51 checks), `--theme light|dark|system`, `--minimized`, `--version`.

## Build

```
python -m PyInstaller --noconfirm --windowed --name "GALAX GPU MASTER" ^
  --icon "app\galax_gpu_master.ico" ^
  --add-data "app\galax_gpu_master.png;." --add-data "app\galax_gpu_master.ico;." ^
  --add-data "app\gcmm_wallpaper.jpg;." ^
  --add-data "src\galax\native\lhm\LibreHardwareMonitorLib.dll;native/lhm" ^
  --add-data "src\galax\native\lhm\HidSharp.dll;native/lhm" ^
  --add-data "src\galax\native\lhm\System.Management.dll;native/lhm" ^
  src\main.py
```

Add `--onefile` for the portable build. Either way, copy the OpenRGB directory into the output `tools\OpenRGB\`
afterwards — it is kept out of the bundle so the single-file build stays small and starts fast.

## Version history

Every old version is kept, never overwritten or deleted.

| Version | Build | Highlights |
| --- | --- | --- |
| v5.4 | 5.4.0.0101 | Fixed the 4–9 s freeze on the System Tools page (checks and process list moved to threads), process enumeration via `tasklist`, cached portable-mode probe; fixed the shortcut not raising the window on second launch (foreground-right handover) |
| v5.3 | 5.3.0.0101 | Removed the Remote Control page and relay module; restored the RGB page (OpenRGB SDK, verified on real hardware) |
| v5.2 | 5.2.0.0101 | Single instance via local socket; faster startup (PDH init off the UI thread, WMI signature cache, folder build) |
| v5.1 | 5.1.0.0101 | Added APP MONITOR resource-monitoring centre (7 pages, PDH + Win32 process sampling) |
| v5.0 | 5.0.0.0101 | Added remote control (phone pairing, telemetry relay); removed in v5.3 |
| v2.4 | 2.4.0.1226 | Added the CPU FAN centre (LibreHardwareMonitor channel) |
| v2.2 | 2.2.0.1224 | Added motherboard ARGB lighting (OpenRGB SDK client) |
| v2.0 | 2.0.0.1221 | Rewritten as a ten-page UI; added light mode that follows the system; fixed dead toggles in UI and tray |

## Screenshots

Dark: `screenshots/shot_home.png`, `shot_monitor.png`, `shot_fan.png`, `shot_tools.png`,
`v54_rgb.png` (lighting), `v54_tools.png` (V5.4 system tools with async loading).
Light and wallpaper skins: `light_home.png`, `gcmm_home.png`. The rest lives in `screenshots/`.

## Data honesty

Every number on screen comes from a real interface: NVML, nvidia-smi, PDH counters, the registry and system event
logs. When a capability is missing the UI says “unavailable / requires administrator / no sensor” — no fake data,
no dead buttons.

## Licence

No open-source licence is attached; all rights reserved. Please contact the author before reuse or redistribution.
