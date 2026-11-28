"""本地托盘最近一次监测结果（仅内存，不落原始文本）。"""
from __future__ import annotations

import copy
import threading
import time
import uuid

from . import tenant

_lock = threading.Lock()
_latest: dict[int, dict] = {}
_SHARED_KEY = 0  # 托盘监测是桌面前台共享结果，普通用户登录后也能看到


def publish(*, text: str, result: dict, source: str = "tray", window: str = "") -> dict:
    payload = {
        "id": uuid.uuid4().hex,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
        "window": window,
        "text": text or "",
        "result": result or {},
    }
    with _lock:
        _latest[tenant.user_id()] = payload
        if str(source).startswith("tray"):
            _latest[_SHARED_KEY] = payload
    return copy.deepcopy(payload)


def latest() -> dict | None:
    with _lock:
        payload = _latest.get(tenant.user_id()) or _latest.get(_SHARED_KEY)
        return copy.deepcopy(payload) if payload else None
