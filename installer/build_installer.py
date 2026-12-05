"""构建安装程序：打包载荷 + PyInstaller（requireAdministrator 清单）

python installer\build_installer.py
"""
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP_DIR = os.path.join(ROOT, "app")
EXE = os.path.join(APP_DIR, "GALAX GPU MASTER.exe")
PAYLOAD = os.path.join(HERE, "payload.zip")

PAYLOAD_FILES = [
    (EXE, "GALAX GPU MASTER.exe"),
    (os.path.join(APP_DIR, "galax_gpu_master.png"), "galax_gpu_master.png"),
    (os.path.join(APP_DIR, "galax_gpu_master.ico"), "galax_gpu_master.ico"),
    (os.path.join(ROOT, "版本说明.txt"), "版本说明.txt"),
    (os.path.join(ROOT, "升级方案说明.md"), "升级方案说明.md"),
]


def build_payload():
    missing = [src for src, _ in PAYLOAD_FILES if not os.path.exists(src)]
    if missing:
        raise SystemExit("缺少文件：\n" + "\n".join(missing))
    with zipfile.ZipFile(PAYLOAD, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, name in PAYLOAD_FILES:
            z.write(src, name)
            print(f"  + {name}  {os.path.getsize(src) / 1048576:.1f} MB")
    print(f"载荷：{PAYLOAD}  {os.path.getsize(PAYLOAD) / 1048576:.1f} MB")


def build_exe():
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--uac-admin",
        "--name", "GALAX GPU MASTER 安装程序",
        "--icon", os.path.join(APP_DIR, "galax_gpu_master.ico"),
        "--distpath", HERE,
        "--workpath", os.path.join(ROOT, "build", "setup_work"),
        "--specpath", os.path.join(ROOT, "build"),
        "--add-data", f"{PAYLOAD};.",
        "--add-data", f"{os.path.join(APP_DIR, 'galax_gpu_master.png')};.",
        "--add-data", f"{os.path.join(APP_DIR, 'galax_gpu_master.ico')};.",
        os.path.join(HERE, "setup_app.py"),
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


if __name__ == "__main__":
    build_payload()
    build_exe()
    out = os.path.join(HERE, "GALAX GPU MASTER 安装程序.exe")
    print(f"\n完成：{out}  {os.path.getsize(out) / 1048576:.1f} MB")