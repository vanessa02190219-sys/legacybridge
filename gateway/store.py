"""SQLite：执行记录 + 意图历史。jsonl 仅作一次性导入。

executor 仍写 jsonl（M0 审计链不动）；网关列表以 SQLite 为准。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# 详情接口给「全文」，但全文上限由写入层钉死：executor 已截 500，
# 这里再兜一道，防直接写库/未来调用方塞超长 stdout。
MAX_STDOUT_TAIL = 500


class Store:
    def __init__(self, db_path: Path, jsonl_path: Path | None = None):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init()
        if jsonl_path and Path(jsonl_path).exists():
            self.import_jsonl(Path(jsonl_path))

    def _init(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT,
                    tool TEXT,
                    params TEXT,
                    confirmed INTEGER,
                    exit_code INTEGER,
                    duration REAL,
                    stdout_tail TEXT,
                    blocked TEXT
                );
                CREATE TABLE IF NOT EXISTS intent_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT,
                    session_id TEXT,
                    input TEXT,
                    tool TEXT,
                    params TEXT,
                    confidence REAL,
                    refuse INTEGER,
                    ask TEXT,
                    can_confirm INTEGER,
                    reason TEXT
                );
                CREATE TABLE IF NOT EXISTS meta (
                    k TEXT PRIMARY KEY,
                    v TEXT
                );
                """
            )
            self._conn.commit()

    def _imported(self) -> bool:
        row = self._conn.execute("SELECT v FROM meta WHERE k='jsonl_imported'").fetchone()
        return bool(row)

    def import_jsonl(self, jsonl_path: Path) -> int:
        """只导入一次。已导入则跳过。"""
        with self._lock:
            if self._imported():
                return 0
            n = 0
            for line in jsonl_path.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._insert_exec_unlocked(rec)
                n += 1
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(k,v) VALUES('jsonl_imported','1')")
            self._conn.commit()
            return n

    def _insert_exec_unlocked(self, rec: dict) -> int:
        cur = self._conn.execute(
            """INSERT INTO executions(ts,tool,params,confirmed,exit_code,duration,stdout_tail,blocked)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                rec.get("ts") or _now(),
                rec.get("tool"),
                json.dumps(rec.get("params") or {}, ensure_ascii=False),
                1 if rec.get("confirmed") else 0,
                rec.get("exit_code"),
                rec.get("duration") or 0,
                (rec.get("stdout_tail") or "")[:MAX_STDOUT_TAIL],
                rec.get("blocked"),
            ),
        )
        return int(cur.lastrowid)

    def insert_execution(self, rec: dict) -> int:
        with self._lock:
            i = self._insert_exec_unlocked(rec)
            self._conn.commit()
            return i

    def insert_intent(self, rec: dict) -> int:
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO intent_history
                   (ts,session_id,input,tool,params,confidence,refuse,ask,can_confirm,reason)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    rec.get("ts") or _now(),
                    rec.get("session_id") or "anon",
                    rec.get("input") or "",
                    rec.get("tool"),
                    json.dumps(rec.get("params") or {}, ensure_ascii=False),
                    rec.get("confidence") or 0,
                    1 if rec.get("refuse") else 0,
                    rec.get("ask"),
                    1 if rec.get("can_confirm") else 0,
                    rec.get("reason"),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def _row_exec(self, row: sqlite3.Row) -> dict:
        rec: dict[str, Any] = dict(row)
        try:
            rec["params"] = json.loads(rec["params"] or "{}")
        except json.JSONDecodeError:
            rec["params"] = {}
        rec["confirmed"] = bool(rec.get("confirmed"))
        rec["blocked"] = rec.get("blocked")
        tail = rec.get("stdout_tail") or ""
        rec["stdout_len"] = len(tail)
        return rec

    def list_executions(self, limit: int = 20) -> list[dict]:
        """最近 limit 条，返回按 id 升序（旧→新）；stdout_tail 截 200 字。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM executions ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        recs = [self._row_exec(r) for r in reversed(rows)]
        for rec in recs:
            rec["stdout_tail"] = (rec.get("stdout_tail") or "")[:200]
        return recs

    def get_execution(self, exec_id: int) -> dict | None:
        """单条全文（写入层上限 MAX_STDOUT_TAIL=500）。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM executions WHERE id=?", (exec_id,)
            ).fetchone()
        return self._row_exec(row) if row else None

    def list_intent(self, session_id: str | None = None, limit: int = 20) -> list[dict]:
        """最近 limit 条，按 id 升序（旧→新）——与 list_executions 同约定。"""
        with self._lock:
            if session_id:
                rows = self._conn.execute(
                    "SELECT * FROM intent_history WHERE session_id=? ORDER BY id DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM intent_history ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        out = []
        for row in reversed(rows):
            rec = dict(row)
            try:
                rec["params"] = json.loads(rec["params"] or "{}")
            except json.JSONDecodeError:
                rec["params"] = {}
            rec["refuse"] = bool(rec.get("refuse"))
            rec["can_confirm"] = bool(rec.get("can_confirm"))
            out.append(rec)
        return out

    def clear_intent_session(self, session_id: str) -> int:
        """清空某会话的意图历史（UI 对话记录）。执行日志不动。"""
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM intent_history WHERE session_id=?", (session_id,))
            self._conn.commit()
            return cur.rowcount
