"""临时对话库：按 用户 + 对方 id 隔离保存，1 天 TTL。

统一键名：{user_key}:c:{contact_id}，例如 u1001:root:c:~。
旧版仅按 contact_id 存储的数据在首次连接时自动迁移到 root（u1001:root）。
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import tenant, user_storage
from .analyzer import extract_suspicious_snippets

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "conversations.db"
TTL_DAYS = 1

_COLUMNS = """
    conversation_key TEXT PRIMARY KEY,
    user_id          INTEGER NOT NULL,
    user_key         TEXT NOT NULL,
    contact_id       TEXT NOT NULL,
    contact_name     TEXT NOT NULL,
    window_title     TEXT,
    text             TEXT,
    risk_score       INTEGER DEFAULT 0,
    risk_level       TEXT,
    risk_label       TEXT,
    summary          TEXT,
    result_json      TEXT,
    created_at       TEXT,
    updated_at       TEXT,
    expires_at       TEXT,
    UNIQUE(user_key, contact_id)
"""


def _db_path(user_id: int) -> Path:
    if int(user_id) == 1001:
        return DB_PATH
    return user_storage.db_path(int(user_id), "conversations.db")


def _connect_for(user_id: int) -> sqlite3.Connection:
    path = _db_path(int(user_id))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-4000")
    return conn


def _connect() -> sqlite3.Connection:
    return _connect_for(tenant.user_id())


def ensure_user_db(user_id: int) -> None:
    """Create the dedicated conversation DB at registration/first login."""
    uid = int(user_id)
    with closing(_connect_for(uid)) as conn:
        _init(conn)
        if uid != 1001 and DB_PATH.exists():
            existing = conn.execute("SELECT COUNT(*) FROM conversations WHERE user_id = ?", (uid,)).fetchone()[0]
            if not existing:
                src = sqlite3.connect(DB_PATH, timeout=5)
                src.row_factory = sqlite3.Row
                try:
                    rows = src.execute("SELECT * FROM conversations WHERE user_id = ?", (uid,)).fetchall()
                except sqlite3.Error:
                    rows = []
                finally:
                    src.close()
                for row in rows:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO conversations
                            (conversation_key, user_id, user_key, contact_id, contact_name,
                             window_title, text, risk_score, risk_level, risk_label, summary,
                             result_json, created_at, updated_at, expires_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [row[k] for k in ("conversation_key", "user_id", "user_key", "contact_id",
                                          "contact_name", "window_title", "text", "risk_score",
                                          "risk_level", "risk_label", "summary", "result_json",
                                          "created_at", "updated_at", "expires_at")],
                    )
                conn.commit()


def _create_table(conn: sqlite3.Connection) -> None:
    conn.execute(f"CREATE TABLE IF NOT EXISTS conversations ({_COLUMNS})")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_conversations_user ON conversations(user_id, updated_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_conversations_expire ON conversations(expires_at)")


def _init(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(conversations)").fetchall()}
    if columns and "user_key" not in columns:
        # 旧版表：只有 contact_id 主键。整体迁移到 root 租户。
        conn.execute("ALTER TABLE conversations RENAME TO conversations_legacy")
        _create_table(conn)
        conn.execute(
            """
            INSERT INTO conversations
                (conversation_key, user_id, user_key, contact_id, contact_name,
                 window_title, text, risk_score, risk_level, risk_label, summary,
                 result_json, created_at, updated_at, expires_at)
            SELECT 'u1001:root:c:' || contact_id, 1001, 'u1001:root', contact_id,
                   contact_name, window_title, text, risk_score, risk_level,
                   risk_label, summary, result_json, created_at, updated_at, expires_at
            FROM conversations_legacy
            """
        )
        conn.execute("DROP TABLE conversations_legacy")
        conn.commit()
    else:
        _create_table(conn)
        conn.commit()


def _merge_texts(old: str, new: str) -> str:
    """按行去重合并，保留对方所有历史消息（窗口滚动后旧消息不丢失）。"""
    if not old or not new:
        return new or old
    old_lines = [line for line in old.splitlines() if line.strip()]
    new_lines = [line for line in new.splitlines() if line.strip()]
    if not old_lines:
        return new
    seen = set(old_lines)
    merged = list(old_lines)
    for line in new_lines:
        if line not in seen:
            merged.append(line)
            seen.add(line)
    return "\n".join(merged)


def _now_text() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def get_full_text(contact_id: str) -> str:
    """返回当前用户某联系人的完整累积文本（供 AI 阅读上下文）。"""
    with closing(_connect()) as conn:
        _init(conn)
        row = conn.execute(
            "SELECT text FROM conversations WHERE user_id = ? AND contact_id = ?",
            [tenant.user_id(), contact_id],
        ).fetchone()
        return str(row["text"] or "") if row else ""


def clear_user(user_id: int) -> int:
    """注销时清空该用户全部对话记录。"""
    with closing(_connect_for(int(user_id))) as conn:
        _init(conn)
        changed = conn.execute("DELETE FROM conversations WHERE user_id = ?", [int(user_id)]).rowcount
        conn.commit()
        return int(changed or 0)


def cleanup() -> int:
    """清理所有租户的过期对话，返回删除条数。"""
    now = _now_text()
    with closing(_connect()) as conn:
        _init(conn)
        changed = conn.execute("DELETE FROM conversations WHERE expires_at < ?", [now]).rowcount
        conn.commit()
        return int(changed or 0)


def save(*, contact_id: str, contact_name: str, window_title: str, text: str,
         result: dict[str, Any]) -> bool:
    """保存对方聊天数据；同一用户+联系人按行去重合并，保留全部历史消息。"""
    if not text.strip():
        return False
    score = int(result.get("risk_score", 0))
    now = datetime.now()
    user_id = tenant.user_id()
    user_key = tenant.user_key()
    key = tenant.make_conversation_key(user_key, contact_id)
    with closing(_connect()) as conn:
        _init(conn)
        row = conn.execute(
            "SELECT text, risk_score, risk_level, risk_label, summary, result_json FROM conversations WHERE user_id = ? AND contact_id = ?",
            [user_id, contact_id],
        ).fetchone()
        merged = _merge_texts(str(row["text"] or "") if row else "", text)
        # 证据保留最高风险：后续低风险消息不能把已发现的 93 分覆盖成 5 分。
        if row and int(row["risk_score"] or 0) > score:
            score = int(row["risk_score"] or 0)
            risk_level = row["risk_level"]
            risk_label = row["risk_label"]
            summary = row["summary"]
            result_json = row["result_json"]
        else:
            risk_level = result.get("risk_level")
            risk_label = result.get("risk_label")
            summary = str(result.get("summary", ""))[:1000]
            result_json = json.dumps(result, ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO conversations
                (conversation_key, user_id, user_key, contact_id, contact_name,
                 window_title, text, risk_score, risk_level, risk_label, summary,
                 result_json, created_at, updated_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(conversation_key) DO UPDATE SET
                contact_name=excluded.contact_name,
                window_title=excluded.window_title,
                text=excluded.text,
                risk_score=excluded.risk_score,
                risk_level=excluded.risk_level,
                risk_label=excluded.risk_label,
                summary=excluded.summary,
                result_json=excluded.result_json,
                updated_at=excluded.updated_at,
                expires_at=excluded.expires_at
            """,
            [
                key, user_id, user_key, contact_id, contact_name,
                window_title, merged, score, risk_level, risk_label,
                summary, result_json,
                now.isoformat(sep=" ", timespec="seconds"),
                now.isoformat(sep=" ", timespec="seconds"),
                (now + timedelta(days=TTL_DAYS)).isoformat(sep=" ", timespec="seconds"),
            ],
        )
        conn.commit()
    return True


def list_contacts() -> list[dict[str, Any]]:
    cleanup()
    with closing(_connect()) as conn:
        _init(conn)
        rows = conn.execute(
            """
            SELECT contact_id, contact_name, risk_score, risk_level, risk_label,
                   summary, updated_at, expires_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY risk_score DESC, updated_at DESC
            """,
            [tenant.user_id()],
        ).fetchall()
        return [dict(row) for row in rows]


def get(contact_id: str) -> dict[str, Any] | None:
    cleanup()
    with closing(_connect()) as conn:
        _init(conn)
        row = conn.execute(
            "SELECT * FROM conversations WHERE user_id = ? AND contact_id = ?",
            [tenant.user_id(), contact_id],
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data.pop("conversation_key", None)
        try:
            data["result"] = json.loads(data.pop("result_json") or "{}")
        except json.JSONDecodeError:
            data["result"] = {}
        full_text = data.pop("text", "") or ""
        data["text"] = extract_suspicious_snippets(full_text, data.get("result"))
        return data


def delete(contact_id: str) -> bool:
    with closing(_connect()) as conn:
        _init(conn)
        changed = conn.execute(
            "DELETE FROM conversations WHERE user_id = ? AND contact_id = ?",
            [tenant.user_id(), contact_id],
        ).rowcount
        conn.commit()
        return bool(changed)
