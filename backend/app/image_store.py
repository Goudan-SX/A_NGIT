# -*- coding: utf-8 -*-
"""Per-user image collection store (dedicated SQLite DB per user)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from . import user_storage

_SCHEMA = """
CREATE TABLE IF NOT EXISTS image_captures (
    id              TEXT PRIMARY KEY,
    user_id         INTEGER NOT NULL,
    name            TEXT,
    captured_at     TEXT,
    thumbnail       TEXT,
    score           INTEGER DEFAULT 0,
    level           TEXT,
    label           TEXT,
    summary         TEXT,
    ocr_text        TEXT,
    scam_type       TEXT,
    source          TEXT,
    components_json TEXT,
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS ix_image_captures_user ON image_captures(user_id, updated_at DESC);
"""


def ensure_user_db(user_id: int) -> None:
    path = user_storage.db_path(user_id, "images.db")
    with closing(sqlite3.connect(path, timeout=10)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.executescript(_SCHEMA)
        conn.commit()


def _connect(user_id: int) -> sqlite3.Connection:
    path = user_storage.db_path(user_id, "images.db")
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-4000")
    conn.executescript(_SCHEMA)
    return conn


def list_items(user_id: int) -> list[dict[str, Any]]:
    with closing(_connect(user_id)) as conn:
        rows = conn.execute(
            "SELECT * FROM image_captures WHERE user_id = ? ORDER BY updated_at DESC LIMIT 24",
            (int(user_id),),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            try:
                item["components"] = json.loads(item.pop("components_json") or "[]")
            except json.JSONDecodeError:
                item["components"] = []
            item["time"] = item.pop("captured_at", "")
            item["ocrText"] = item.pop("ocr_text", "")
            item["scamType"] = item.pop("scam_type", "")
            items.append(item)
        return items


def save_item(user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    item_id = str(payload.get("id") or "").strip() or ("cap-" + uuid.uuid4().hex[:16])
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    components = payload.get("components") or []
    with closing(_connect(user_id)) as conn:
        conn.execute(
            """
            INSERT INTO image_captures
                (id, user_id, name, captured_at, thumbnail, score, level, label,
                 summary, ocr_text, scam_type, source, components_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, captured_at=excluded.captured_at,
                thumbnail=excluded.thumbnail, score=excluded.score,
                level=excluded.level, label=excluded.label,
                summary=excluded.summary, ocr_text=excluded.ocr_text,
                scam_type=excluded.scam_type, source=excluded.source,
                components_json=excluded.components_json, updated_at=excluded.updated_at
            """,
            (
                item_id, int(user_id), str(payload.get("name") or "聊天图片"),
                str(payload.get("time") or now), str(payload.get("thumbnail") or ""),
                int(payload.get("score") or 0), str(payload.get("level") or "low"),
                str(payload.get("label") or ""), str(payload.get("summary") or "")[:1000],
                str(payload.get("ocrText") or "")[:8000], str(payload.get("scamType") or ""),
                str(payload.get("source") or "upload"),
                json.dumps(components, ensure_ascii=False), now,
            ),
        )
        conn.commit()
    return {"id": item_id, "updated_at": now}


def delete_item(user_id: int, item_id: str) -> bool:
    with closing(_connect(user_id)) as conn:
        changed = conn.execute(
            "DELETE FROM image_captures WHERE user_id = ? AND id = ?",
            (int(user_id), str(item_id)),
        ).rowcount
        conn.commit()
        return bool(changed)


def clear(user_id: int) -> int:
    with closing(_connect(user_id)) as conn:
        changed = conn.execute("DELETE FROM image_captures WHERE user_id = ?", (int(user_id),)).rowcount
        conn.commit()
        return int(changed or 0)
