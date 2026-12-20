"""进程内任务表——M3 SSE / 轮询共用。不持久化（持久化是 M5 SQLite）。"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}
_MAX = 200


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def create(tool: str, params: dict) -> str:
    jid = new_id()
    rec = {
        "job_id": jid,
        "tool": tool,
        "params": params,
        "status": "queued",   # queued|running|done|blocked
        "stage": "accepted",
        "events": [{"stage": "accepted", "ts": time.time()}],
        "result": None,
        "created": time.time(),
    }
    with _lock:
        _jobs[jid] = rec
        extra = len(_jobs) - _MAX
        if extra > 0:
            # 只淘汰已完结且超龄的任务，绝不挤掉 running（评审问题14）
            now = time.time()
            done_keys = [k for k, v in _jobs.items()
                         if v["status"] in ("done", "blocked") and now - v["created"] > 600]
            for k in done_keys[:extra]:
                _jobs.pop(k, None)
            # 仍超额则从最老的已完结开始
            while len(_jobs) > _MAX:
                rest = [k for k, v in _jobs.items() if v["status"] in ("done", "blocked")]
                if not rest:
                    break
                _jobs.pop(rest[0], None)
    return jid


def emit(jid: str, stage: str, extra: dict | None = None) -> None:
    with _lock:
        job = _jobs.get(jid)
        if not job:
            return
        ev = {"stage": stage, "ts": time.time()}
        if extra:
            ev.update(extra)
        job["events"].append(ev)
        job["stage"] = stage
        if stage == "running":
            job["status"] = "running"


def finish(jid: str, result: dict, blocked: str | None) -> None:
    with _lock:
        job = _jobs.get(jid)
        if not job:
            return
        job["result"] = result
        job["status"] = "blocked" if blocked else "done"
        job["stage"] = "blocked" if blocked else "done"
        job["events"].append({"stage": job["stage"], "ts": time.time()})


def get(jid: str) -> dict | None:
    with _lock:
        job = _jobs.get(jid)
        return dict(job) if job else None


def snapshot(jid: str) -> dict | None:
    """轮询用：短字段，不含全文 stdout。"""
    job = get(jid)
    if not job:
        return None
    r = job.get("result") or {}
    return {
        "job_id": jid,
        "tool": job["tool"],
        "status": job["status"],
        "stage": job["stage"],
        "blocked": r.get("blocked"),
        "exit_code": r.get("exit_code"),
        "stdout_len": r.get("stdout_len", 0),
        "stdout_preview": r.get("stdout_preview", ""),
        "duration": r.get("duration"),
        "poll_hint": "SSE 3s 无消息则每 2s GET /api/jobs/{id}",
    }
