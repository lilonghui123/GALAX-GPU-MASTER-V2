"""使用统计与 CSV 导出"""
import csv
import time

from .history import get_history


def range_of(kind):
    """kind: today / week / month → (起始日, 结束日, 中文名)"""
    now = time.localtime()
    today = time.strftime("%Y-%m-%d", now)
    if kind == "week":
        start = time.strftime("%Y-%m-%d", time.localtime(time.time() - 6 * 86400))
        return start, today, "最近 7 天"
    if kind == "month":
        start = time.strftime("%Y-%m-%d", time.localtime(time.time() - 29 * 86400))
        return start, today, "最近 30 天"
    return today, today, "今日"


def usage_rows(kind="today"):
    start, end, label = range_of(kind)
    rows = get_history().usage(start, end)
    out = []
    for r in rows:
        exe, name, sec, cpu_sum, gpu_sum, mem_sum, nu, nd, samples = r
        samples = samples or 0
        out.append({
            "exe": exe, "name": name or exe,
            "seconds": sec or 0,
            "cpu": (cpu_sum / samples) if samples else 0.0,
            "gpu": (gpu_sum / samples) if samples else 0.0,
            "mem": (mem_sum / samples) if samples else 0.0,
            "net_up_mb": (nu or 0),
            "net_down_mb": (nd or 0),
        })
    return out, label


def totals(rows):
    return {
        "apps": len(rows),
        "seconds": sum(r["seconds"] for r in rows),
        "net_up": sum(r["net_up_mb"] for r in rows),
        "net_down": sum(r["net_down_mb"] for r in rows),
        "cpu": sum(r["cpu"] for r in rows),
    }


def export_csv(path, kind="today"):
    rows, label = usage_rows(kind)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["应用", "可执行文件", "统计范围", "运行时长(分钟)",
                    "平均CPU(%)", "平均GPU(%)", "平均内存(MB)", "上传(MB)", "下载(MB)"])
        for r in rows:
            w.writerow([r["name"], r["exe"], label, round(r["seconds"] / 60, 1),
                        round(r["cpu"], 1), round(r["gpu"], 1), round(r["mem"], 1),
                        round(r["net_up_mb"], 2), round(r["net_down_mb"], 2)])
    return len(rows)
