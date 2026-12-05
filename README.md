# GALAX GPU MASTER V2.1

影驰显卡驱动管理与性能监控工具，Windows 桌面程序。十页界面，深色 / 浅色双外观并可跟随系统，另有「甘城猫猫」壁纸皮肤；监控数据全部来自 NVIDIA 官方 NVML / NVAPI，调节操作走 nvidia-smi 与 NVML 官方接口，主板 ARGB 灯光走 OpenRGB 服务的 SDK 协议。

> 非官方项目，由个人开发，与影驰（GALAX）、NVIDIA 无隶属或授权关系。软件不改显卡 BIOS、不替换驱动文件。

## 功能

| 页面 | 内容 |
| --- | --- |
| 首页 | 显卡身份、温度/占用/频率/功耗/风扇、实时曲线、本次运行统计 |
| 显卡信息 | 型号、VBIOS、PCIe 链路、显存、驱动版本、子系统 ID 等只读信息 |
| 性能监控 | 多指标历史曲线、采样间隔与保留点数、CSV 导出 |
| 驱动管理 | 当前驱动诊断、官方版本比对、驱动备份与还原、系统驱动事件 |
| 超频调节 | 功耗上限 / 温度上限 / 核心与显存偏移，支持保存与恢复默认 |
| 风扇控制 | 七种模式（自动/静音/性能/全速/手动/自定义曲线/零转速）、可拖拽曲线、过温保护、方案保存 |
| 灯光控制 | 主板 ARGB：19 种灯效、颜色直写、三个接口灯珠数与分区上色、灯效方案 |
| 游戏管理 | 游戏库、启动与运行时长记录、会话导出 |
| 系统工具 | 进程列表、GPU 占用来源、事件日志查看、检测报告导出 |
| 设置中心 | 外观（跟随系统 / 深色 / 浅色 / 甘城猫猫）、采样、托盘行为、日志保留、更新源 |

### 风扇控制中心

- 七种模式，曲线任意拖点（至少 3 点），带滞回与写入间隔，避免频繁抖动。
- 过温阈值触发强制全速，负载过高自动加码，失败立即回落到驱动自动策略。
- 方案存 JSON，可开机自动加载。
- **写入需要管理员权限**；标准权限下只读监控，界面会明确标注“需要管理员权限”，不会假装写入成功。
- 本机实测（RTX 5060）：静音 30%、性能 65%、全速 97%、手动 40%→41%、自定义 65℃→52%、过温 90℃→97%，恢复原厂 policy 正常。
- 已知硬件限制：该卡不提供 RPM 传感器（NVML 返回 25），界面显示“无传感器”；零转速 0% 写入被接受但回读 34–48%，判定为不支持，按钮置灰。

### 灯光控制（RGB）

- 通道是 [OpenRGB](https://openrgb.org/) 的 SDK：程序自己实现客户端（`core/sdk.py`，16 字节 `ORGB` 包头），不引入其 GPLv3 Python 绑定。
- 灯效模式表、当前模式、颜色、每个 ARGB 接口的灯珠数全部读自设备；写入后立即回读，回读不一致直接报失败。
- 本机实测：ASUS PRIME B550M-K ARGB，19 种灯效、3 个 Addressable RGB Header（0–500 颗），
  切 Direct→Breathing 回读 `active_mode=3`、颜色 `#E48AA8`，分区灯珠数 12 ⇄ 8 写入回读一致。
- 限制如实写明：该主板灯控没有亮度通道，所以没有亮度滑条；接口当前 0 颗灯珠（未接灯带），
  接上灯带后填灯珠数才能逐颗上色；停止服务后主板会回落自身默认灯效。
- 打包版把精简 OpenRGB（去掉 12 MB 用不到的 dxcompiler/dxil）压成 14 MB 的 `tools/openrgb.zip` 随 EXE 分发，首次进页面解到 `data/tools`。

## 下载（免安装）

不想装 Python 环境可以直接下编译好的版本：

- 便携版：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/latest/download/GALAX-GPU-MASTER-Portable-Build1223.exe
- 安装程序：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/latest/download/GALAX-GPU-MASTER-Setup-Build1223.exe
- 版本说明：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases
## 版本记录

旧版本一律保留，不覆盖、不删除。

| 版本 | 构建 | 主要变化 | 下载 |
| --- | --- | --- | --- |
| v2.1.0 | 2.1.0.1223 | 新增「灯光控制」页：Mainboard ARGB 19 种灯效、颜色直写、三个接口灯珠数与方案；自研 OpenRGB SDK 客户端，写入后回读校验 | [Release v2.1.0](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/tag/v2.1.0) |
| v2.0.1 | 2.0.0.1222 | 新增「甘城猫猫」壁纸取色主题，外观支持 跟随系统 / 深色 / 浅色 / 甘城猫猫 四档 | [Release v2.0.1](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/tag/v2.0.1) |
| v2.0.0 | 2.0.0.1221 | 新增浅色模式并跟随系统；修复界面与托盘开关点击无效、设置中心点不动 | [Release v2.0.0](https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/tag/v2.0.0) |
## 截图

深色：

![首页](screenshots/shot_home.png)
![性能监控](screenshots/shot_monitor.png)
![风扇控制](screenshots/shot_fan.png)

甘城猫猫（壁纸取色的浅色皮肤）：

![猫猫主题首页](screenshots/gcmm_home.png)
![猫猫主题风扇页](screenshots/gcmm_fan.png)

浅色：

![浅色首页](screenshots/light_home.png)
![浅色风扇控制](screenshots/light_fan.png)

其余页面见 `screenshots/`（十页 + 安装界面）。

灯光控制（深色 / 甘城猫猫 / 浅色）：

![灯光控制](screenshots/shot_rgb.png)
![猫猫主题灯光页](screenshots/rgb_gcmm.png)
![浅色灯光页](screenshots/rgb_light.png)

## 运行

需要 Windows 10/11 64 位、NVIDIA 显卡、Python 3.10+。

```
pip install -r requirements.txt
python src/main.py
```

命令行参数：

```
python src/main.py --shot <页面> <输出png>   # 离屏截图，页面如 home/fan/settings
python src/main.py --selftest               # 自检，报告写 src/logs/selftest_*.txt
python src/main.py --theme light|dark|system # 指定本次启动的外观
python src/main.py --minimized              # 启动后最小化到托盘
```

风扇写入、驱动备份需要管理员权限，建议以管理员身份运行。

## 构建

打包单文件 exe（PyInstaller）：

```
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "GALAX GPU MASTER" --icon "assets\galax_gpu_master.ico" ^
  --add-data "assets\galax_gpu_master.png;." --add-data "assets\galax_gpu_master.ico;." ^
  --add-data "assets\gcmm_wallpaper.jpg;." --add-data "assets\openrgb.zip;tools" ^
  src\main.py
```

安装程序由 `installer/build_installer.py` 生成（PySide6 写的安装向导，内嵌主程序载荷，支持静默安装与卸载）。

`assets\openrgb.zip` 是精简后的 OpenRGB（去掉 dxcompiler/dxil，约 14 MB），首次进灯光页解到数据目录。
仓库不收录该第三方二进制，构建前请从其官方 Release 下载 OpenRGB 1.1 Windows 64 位版，
把解压目录打包成 `assets\openrgb.zip`（压缩包内顶层目录名为 `OpenRGB`）。

仓库不含编译产物：主程序 exe 约 79 MB、安装包约 119 MB，均超出仓库常规托管范围，需要时本地构建或到 Release 下载。

## 目录结构

```
src/
  main.py                 入口，单实例、主题初始化、截图与自检模式
  galax/
    core/                 NVML/NVAPI 采集、风扇控制、驱动管理、设置、日志
    ui/                   主题、主窗口、控件库、十个页面
    tests/                自检用例（57 项）
  devtools/               开发期调试脚本
installer/                安装程序与打包脚本
screenshots/              界面截图
assets/                   图标、猫猫主题壁纸、精简 OpenRGB 包
版本说明.txt              逐版本功能与修正记录
升级方案说明.md            能力矩阵与实现说明
```

## 关于数据真实性

界面上每一项数字都来自真实接口：NVML 采集、nvidia-smi 查询、注册表与系统事件日志。能力不足时显示“不可用 / 需要管理员权限”，不做假数据、不做假按钮。

## 许可

未附开源许可，保留所有权利。如需引用或分发请先联系作者。



