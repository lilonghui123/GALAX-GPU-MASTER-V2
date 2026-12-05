# GALAX GPU MASTER V2.0

影驰显卡驱动管理与性能监控工具，Windows 桌面程序。九页界面，深色 / 浅色双外观并可跟随系统，监控数据全部来自 NVIDIA 官方 NVML / NVAPI，调节操作走 nvidia-smi 与 NVML 官方接口。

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

## 下载（免安装）

不想装 Python 环境可以直接下编译好的版本：

- 便携版：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/latest/download/GALAX-GPU-MASTER-Portable-Build1222.exe
- 安装程序：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases/latest/download/GALAX-GPU-MASTER-Setup-Build1222.exe
- 版本说明：https://github.com/lilonghui123/GALAX-GPU-MASTER-V2/releases
## 版本记录

旧版本一律保留，不覆盖、不删除。

| 版本 | 构建 | 主要变化 | 下载 |
| --- | --- | --- | --- |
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

其余页面见 `screenshots/`（九页 + 安装界面）。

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
  src\main.py
```

安装程序由 `installer/build_installer.py` 生成（PySide6 写的安装向导，内嵌主程序载荷，支持静默安装与卸载）。

仓库不含编译产物：主程序 exe 约 61 MB、安装包约 105 MB，均超出仓库常规托管范围，需要时本地构建。

## 目录结构

```
src/
  main.py                 入口，单实例、主题初始化、截图与自检模式
  galax/
    core/                 NVML/NVAPI 采集、风扇控制、驱动管理、设置、日志
    ui/                   主题、主窗口、控件库、九个页面
    tests/                自检用例
  devtools/               开发期调试脚本
installer/                安装程序与打包脚本
screenshots/              界面截图
assets/                   图标
版本说明.txt              逐版本功能与修正记录
升级方案说明.md            能力矩阵与实现说明
```

## 关于数据真实性

界面上每一项数字都来自真实接口：NVML 采集、nvidia-smi 查询、注册表与系统事件日志。能力不足时显示“不可用 / 需要管理员权限”，不做假数据、不做假按钮。

## 许可

未附开源许可，保留所有权利。如需引用或分发请先联系作者。



