# -*- coding: utf-8 -*-
"""Compile the standalone Windows client installer (no Python/PowerShell needed)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
SRC = ROOT / "scripts" / "client_setup.cs"
ICON = ROOT / "backend" / "desktop" / "guardian.ico"
OUT_DIR = ROOT / "dist" / "client"
EXE = OUT_DIR / "Guardian-AI-Setup.exe"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not CSC.is_file():
        raise SystemExit(f"找不到 C# 编译器：{CSC}")
    subprocess.run([
        str(CSC), "-nologo", "-target:winexe",
        f"-win32icon:{ICON}",
        f"-out:{EXE}",
        "-reference:Microsoft.CSharp.dll",
        str(SRC),
    ], check=True)
    shutil.copy2(ICON, OUT_DIR / "guardian.ico")
    print(f"客户端安装器：{EXE}")
    print(f"大小：{EXE.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
