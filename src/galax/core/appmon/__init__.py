"""应用监控中心 —— 数据采集与业务层

模块划分：
    pdh        Windows 性能计数器（GPU 引擎 / 显存）
    winproc    原生进程枚举、窗口、数字签名
    gpu        按进程 GPU 使用率与显存占用（PDH，真实数据）
    netstat    按进程 TCP 流量（ESTATS，需管理员权限，否则明确 N/A）
    classify   应用分类（自动规则 + 用户自定义）
    history    SQLite 历史库（30 秒聚合，默认保留 7 天）
    alerts     阈值报警（持续时长、冷却）
    procmgr    进程处置与开机启动项
    stats      使用统计与 CSV 导出
    collector  采集线程与对外快照
"""
from .collector import AppMonitor, AppSample, ProcSample, amon

__all__ = ["AppMonitor", "AppSample", "ProcSample", "amon"]
