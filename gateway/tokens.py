"""一次性 confirm_token：绑 tool + params 哈希 + session，TTL，用过即废。"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from typing import Any

_lock = threading.Lock()
_store: dict[str, dict[str, Any]] = {}


def _purge_expired() -> None:
    """调用方须已持锁。清掉过期 token，防长期运行内存缓涨（评审问题11）。"""
    now = time.time()
    expired = [k for k, v in _store.items() if v["expires"] <= now]
    for k in expired:
        _store.pop(k, None)


def _hash(tool: str, params: dict, session_id: str) -> str:
    blob = json.dumps({"tool": tool, "params": params, "sid": session_id},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def issue(tool: str, params: dict, session_id: str, ttl: int = 300) -> str:
    token = secrets.token_urlsafe(24)
    rec = {
        "tool": tool,
        "params": params,
        "session_id": session_id,
        "digest": _hash(tool, params, session_id),
        "exp": time.time() + ttl,
        "expires": time.time() + ttl,
        "used": False,
    }
    with _lock:
        _purge_expired()
        _store[token] = rec
    return token


def consume(token: str) -> tuple[dict | None, str]:
    """成功返回 (record, '')；失败 (None, reason)。用过/过期/不存在都失败。"""
    now = time.time()
    with _lock:
        rec = _store.get(token)
        if not rec:
            return None, "token 无效"
        if rec["used"]:
            return None, "token 已使用（拒绝重放）"
        if now > rec["exp"]:
            rec["used"] = True
            return None, "token 已过期"
        rec["used"] = True
        return dict(rec), ""
