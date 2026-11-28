# -*- coding: utf-8 -*-
"""Per-user storage paths. Each normal user gets a dedicated SQLite database folder."""
from __future__ import annotations

from pathlib import Path

DATA_ROOT = Path(__file__).resolve().parent.parent / "data" / "users"


def user_dir(user_id: int) -> Path:
    return DATA_ROOT / f"u{int(user_id)}"


def ensure_user_workspace(user_id: int) -> Path:
    path = user_dir(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path(user_id: int, name: str) -> Path:
    path = user_dir(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path / name
