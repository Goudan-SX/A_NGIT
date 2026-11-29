# -*- coding: utf-8 -*-
"""Build Guardian-AI server and client release ZIPs (no secrets/runtime data)."""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "dist"
SKIP_DIRS = {".git", ".dsh-meow", ".venv", "node_modules", "__pycache__", "dist", ".pytest_cache"}
SKIP_PARTS = {("docs", "previews"), ("docs", "测试用")}
SKIP_SUFFIXES = {".pyc", ".log", ".pid", ".bak"}
DATA_ALLOW = {
    "backend/data/case_library.csv",
    "backend/data/guardian_cases.json",
    "backend/data/fraud_stats.json",
    "backend/data/detection_chains.json",
    "backend/data/guardian_keywords.json",
    "backend/data/uploads/.gitkeep",
    "backend/data/thumbnails/.gitkeep",
}
CLIENT_EXE = OUT_DIR / "client" / "Guardian-AI-Setup.exe"
CLIENT_ICON = OUT_DIR / "client" / "guardian.ico"
CLIENT_README = ROOT / "README_客户端安装说明.md"
SERVER_EXCLUDE = {
    "Client-Setup.bat",
    "测试问题记录_20261129.md",
    "scripts/client_setup.ps1",
    "scripts/client_setup.cs",
    "README_客户端安装说明.md",
}


def version() -> str:
    text = (ROOT / "backend" / "app" / "config.py").read_text(encoding="utf-8")
    match = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "unknown"


def include(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    parts = rel.parts
    if parts and parts[0] == "database":
        return False
    if any(part in SKIP_DIRS for part in parts):
        return False
    if any(parts[:2] == item for item in SKIP_PARTS):
        return False
    if path.name in {".env", "access_key.txt"}:
        return False
    if path.suffix.lower() in SKIP_SUFFIXES:
        return False
    if path.name.startswith("preview-"):
        return False
    if parts[:2] == ("backend", "data"):
        posix = rel.as_posix()
        if posix in DATA_ALLOW:
            return True
        if len(parts) >= 3 and parts[2] == "guardian_source":
            return True
        return False
    return True


def build_zip(entries: list[tuple[Path, str]], zip_name: str, prefix: str) -> Path:
    target = OUT_DIR / zip_name
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path, arcname in entries:
            zf.write(path, f"{prefix}/{arcname}")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (OUT_DIR / (zip_name + ".sha256.txt")).write_text(f"{digest}  {zip_name}\n", encoding="utf-8")
    print(f"已生成：{target}")
    print(f"文件数：{len(entries)}  大小：{target.stat().st_size / 1024 / 1024:.2f} MB")
    print(f"SHA256：{digest}")
    return target


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    ver = version()

    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_client_setup.py")], check=True)

    server_files = sorted(
        p for p in ROOT.rglob("*")
        if p.is_file() and include(p)
        and p.relative_to(ROOT).as_posix() not in SERVER_EXCLUDE
    )
    server_entries = [(p, p.relative_to(ROOT).as_posix()) for p in server_files]
    build_zip(server_entries, f"Guardian-AI_Server_v{ver}_{stamp}.zip", "Guardian-AI-Server")

    print("")
    client_entries = []
    for src, arc in ((CLIENT_EXE, "Guardian-AI-Setup.exe"), (CLIENT_ICON, "guardian.ico"), (CLIENT_README, "README_客户端安装说明.md")):
        if not Path(src).is_file():
            raise SystemExit(f"缺少客户端文件：{src}")
        client_entries.append((Path(src), arc))
    build_zip(client_entries, f"Guardian-AI_Client_v{ver}_{stamp}.zip", "Guardian-AI-Client")


if __name__ == "__main__":
    main()
