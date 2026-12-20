"""LegacyBridge M2 网关骨架。

只做路由：读 YAML 清单、转调 executor、读执行日志。
校验 / 审批 / 超时击杀全部复用 pipeline.executor（M0 已验收，不重写）。

监听 127.0.0.1:8090（本机环回，不对外网暴露执行面）。
M3：POST ?async=1 立即返回 job_id；SSE 只推阶段；3s 无消息则轮询 GET /api/jobs/{id}。
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from executor import execute, load_tool, validate_params  # noqa: E402
from gateway import jobs as jobstore  # noqa: E402
from gateway import intent as intentmod  # noqa: E402
from gateway import intent_8b  # noqa: E402
from gateway import tokens as tokmod  # noqa: E402
from gateway.store import Store  # noqa: E402
import secrets  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None

# 工具名 = YAML 文件名 stem。允许连字符（现有封装器如 close-linked-verifications）
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

_PUBLIC_KEYS = (
    "name", "description", "type", "entry", "params", "timeout",
    "risk", "approval", "invocation", "frontend_hint",
    "audit_warning", "generated_by",
)


class ChatBody(BaseModel):
    text: str
    session_id: str = ""


class ConfirmBody(BaseModel):
    model_config = {"extra": "forbid"}
    token: str


class RunBody(BaseModel):
    params: dict = Field(default_factory=dict)
    token: str = ""  # medium/high 工具必须携带 chat 签发的确认 token（confirmed 自报已废除）


class RiskBody(BaseModel):
    risk: str  # low | medium | high
    admin_token: str = ""  # 降级（high→low/medium）必须携带管理 token


def _safe_name(name: str) -> str:
    if not _NAME_RE.match(name) or ".." in name:
        raise HTTPException(400, "非法工具名")
    return name


def _public_tool(tool: dict, stem: str) -> dict:
    out = {k: tool.get(k) for k in _PUBLIC_KEYS if k in tool}
    out.setdefault("name", stem)
    return out


def _result_payload(r) -> dict:
    tail = r.stdout_tail or ""
    return {
        "tool": r.tool,
        "exit_code": r.exit_code,
        "blocked": r.blocked,
        "stdout_tail": tail,
        "stdout_len": len(tail),
        "stdout_preview": tail[:80],
        "duration": round(getattr(r, "duration", 0) or 0, 3),
        "ts": getattr(r, "ts", None),
        "params": getattr(r, "params", {}),
    }


def _raise_blocked(payload: dict):
    b = payload.get("blocked")
    if b == "whitelist":
        raise HTTPException(404, payload)
    if b == "schema":
        raise HTTPException(400, payload)
    if b == "approval":
        raise HTTPException(403, payload)
    if b in ("type", "entry"):
        raise HTTPException(422, payload)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_app(*, tools_dir: Path | None = None, scripts_dir: Path | None = None,
               log_path: Path | None = None, intent_fn=None,
               confidence_threshold: float | None = None,
               token_ttl: int | None = None, db_path: Path | None = None,
               audit_dir: Path | None = None,
               file_roots: list[Path] | None = None) -> FastAPI:
    """可注入目录，方便 HTTP 层测试不碰正式 tools/。"""
    tools_dir = Path(tools_dir or (ROOT / "tools"))
    log_path = Path(log_path or (ROOT / "logs" / "executions.jsonl"))
    scripts_dir = Path(scripts_dir) if scripts_dir else None
    audit_dir = Path(audit_dir or (ROOT / "real_corpus"))
    if file_roots is None:
        # 工作区可配置（评审问题3）：LB_WORKSPACE 环境变量优先，默认项目根。
        # 不再默认包含 ~/.openclaw/workspace——那是老王个人机路径，客户机没有。
        ws = os.environ.get("LB_WORKSPACE")
        file_roots = [ROOT, Path(ws).resolve()] if ws else [ROOT]
    file_roots = [Path(p).resolve() for p in file_roots]
    if confidence_threshold is None or token_ttl is None:
        try:
            icfg = (yaml.safe_load((ROOT / "pipeline" / "config.yaml").read_text(encoding="utf-8")) or {}).get("intent") or {}
        except Exception:
            icfg = {}
        if confidence_threshold is None:
            confidence_threshold = float(icfg.get("confidence_threshold", 0.6))
        if token_ttl is None:
            token_ttl = int(icfg.get("token_ttl_sec", 300))
    if intent_fn is None:
        # 意图路由两级：0.6B 快通道（LB_REAL_INTENT=1 时加载）→ 8B 语义兜底。
        # 8B 是主力：新说法零训练即时支持；0.6B 只是加速层。
        if os.environ.get("LB_REAL_INTENT") == "1":
            intent_fn = intentmod.get_real_inferrer()

    infer_fast = intent_fn  # 0.6B 或 None
    infer8b = None
    if intent_fn is None and os.environ.get("LB_8B_INTENT", "1") == "1":
        try:
            infer8b = intent_8b.make_8b_inferrer()
        except Exception:
            infer8b = None

    def infer(text: str) -> dict:
        """两级路由：快通道 → 8B 兜底。"""
        if infer_fast is not None:
            try:
                j = infer_fast(text) or {}
            except Exception:
                j = {}
            if j and not j.get("refuse") and j.get("tool"):
                return j  # 快通道给出可执行意图
        if infer8b is not None:
            try:
                j8 = infer8b(text, tools_dir=tools_dir) or {}
                if j8:
                    return j8
            except Exception:
                pass
        return {"refuse": True, "reason": "intent unavailable", "confidence": 0.0}

    db_path = Path(db_path or (ROOT / "logs" / "legacybridge.sqlite"))
    db = Store(db_path, jsonl_path=log_path if Path(log_path).exists() else None)

    # 管理 token：改风险分级（降级）用。默认从环境变量 LB_ADMIN_TOKEN 读取；
    # 未设置时生成随机值并打印到日志（本地单人场景）。
    admin_token = os.environ.get("LB_ADMIN_TOKEN") or secrets.token_hex(16)
    if not os.environ.get("LB_ADMIN_TOKEN"):
        print(f"[gateway] 本地管理 token（改风险分级用）: {admin_token}", flush=True)

    app = FastAPI(title="LegacyBridge Gateway", version="m5")
    app.state.tools_dir = tools_dir
    app.state.admin_token = admin_token

    # ---- DNS rebinding 防护：只接受环回 Host，跨源请求拒绝 ----
    ALLOWED_HOSTS = {"127.0.0.1:8090", "localhost:8090"}

    @app.middleware("http")
    async def _local_guard(request, call_next):
        host = (request.headers.get("host") or "").lower()
        origin = request.headers.get("origin")
        if host and host not in ALLOWED_HOSTS:
            return JSONResponse(status_code=403, content={"detail": f"非法 Host: {host}"})
        # 浏览器跨源请求（DNS rebinding / CSRF）带 Origin；本机前端同源或无 Origin（curl）放行
        if origin:
            try:
                from urllib.parse import urlparse
                ohost = urlparse(origin).netloc.lower()
                if ohost not in ALLOWED_HOSTS:
                    return JSONResponse(status_code=403, content={"detail": f"非法 Origin: {origin}"})
            except Exception:
                return JSONResponse(status_code=403, content={"detail": "Origin 解析失败"})
        return await call_next(request)

    app.state.scripts_dir = scripts_dir
    app.state.log_path = log_path

    @app.get("/health")
    def health():
        n = len(list(tools_dir.glob("*.yaml")))
        return {"status": "ok", "tools": n, "bind": "127.0.0.1:8090"}

    @app.get("/api/tools")
    def list_tools():
        items = []
        for p in sorted(tools_dir.glob("*.yaml")):
            try:
                data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            except Exception:
                continue
            items.append(_public_tool(data, p.stem))
        return {"count": len(items), "tools": items}

    @app.get("/api/tools/{name}")
    def get_tool(name: str):
        name = _safe_name(name)
        try:
            data = load_tool(tools_dir, name)
        except FileNotFoundError:
            raise HTTPException(404, f"工具未注册: {name}")
        return _public_tool(data, name)

    @app.patch("/api/tools/{name}/risk")
    def set_risk(name: str, body: RiskBody):
        """人工改风险分级（写回 YAML）。
        降级（high→medium/low）必须携带管理 token；升级自由。
        每次改级写审计记录（who/when/from/to），覆盖无痕即后门。"""
        name = _safe_name(name)
        if body.risk not in ("low", "medium", "high"):
            raise HTTPException(400, "risk 只能是 low/medium/high")
        p = tools_dir / f"{name}.yaml"
        if not p.exists():
            raise HTTPException(404, f"工具未注册: {name}")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception as e:
            raise HTTPException(500, f"YAML 解析失败: {e}")
        old_risk = data.get("risk") or "medium"
        order = {"low": 0, "medium": 1, "high": 2}
        if order[body.risk] < order[old_risk]:
            if not secrets.compare_digest(body.admin_token, admin_token):
                raise HTTPException(403, "降级风险分级需要管理 token（LB_ADMIN_TOKEN，见网关启动日志）")
        data["risk"] = body.risk
        data["approval"] = "auto" if body.risk == "low" else "manual"
        data["risk_changed"] = {
            "from": old_risk, "to": body.risk, "ts": datetime.now().isoformat(timespec="seconds"),
            "by": "gateway-api",
        }
        p.write_text(yaml.dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return {"name": name, "risk": body.risk, "previous": old_risk,
                "approval": data["approval"], "note": "已写回 YAML，立即生效；改级已记录"}

    @app.post("/api/chat")
    def chat(body: ChatBody):
        """理解确认卡。只签发 token，不执行。"""
        sid = body.session_id or "anon"
        raw = infer(body.text) or {}
        stems = intentmod.catalog_stems(tools_dir)

        def _save(card):
            db.insert_intent({k: v for k, v in card.items() if k != "confirm_token"})
            return card
        card = {
            "input": body.text,
            "session_id": sid,
            "tool": None,
            "params": raw.get("params") or {},
            "confidence": float(raw["confidence"]) if raw.get("confidence") is not None else None,
            "ask": raw.get("ask"),
            "refuse": bool(raw.get("refuse")),
            "reason": raw.get("reason"),
            "confirm_token": None,
            "can_confirm": False,
            "closest": [],
        }
        if card["refuse"]:
            return _save(card)
        resolved = intentmod.resolve_name(raw.get("tool"), stems)
        if not resolved:
            card["refuse"] = True
            card["reason"] = "没有找到对应工具"
            card["closest"] = intentmod.closest(str(raw.get("tool") or body.text), stems)
            return _save(card)
        card["tool"] = resolved
        try:
            tool = load_tool(tools_dir, resolved)
        except FileNotFoundError:
            card["refuse"] = True
            card["reason"] = "没有找到对应工具"
            return _save(card)
        # 默认子命令兜底：heartbeat-log 给了 body 没 cmd → 按 note 追加一行
        if resolved == "heartbeat-log" and not card["params"].get("cmd") and card["params"].get("body"):
            card["params"]["cmd"] = "note"
        if (tool.get("risk") or "medium") == "high":
            card["reason"] = "high 风险禁止由模型触发"
            card["ask"] = card["ask"] or "请在脚本层人工操作"
            return _save(card)
        if card["confidence"] is not None and card["confidence"] < confidence_threshold:
            card["ask"] = card["ask"] or "我不太确定，请确认工具和参数"
            return _save(card)
        ok, why = validate_params(tool, card["params"])
        if not ok:
            card["ask"] = why
            return _save(card)
        card["confirm_token"] = tokmod.issue(
            resolved, card["params"], sid, ttl=token_ttl)
        card["can_confirm"] = True
        return _save(card)

    @app.post("/api/chat/confirm")
    def chat_confirm(body: ConfirmBody):
        rec, err = tokmod.consume(body.token)
        if err:
            raise HTTPException(409, err)
        # session_id 在签发时写入 rec 并进入 digest（防存储被改 tool/params/sid）。
        # v1 免登录：confirm 只收 token（克劳 ④），token 即能力。
        # 请求里再要 session_id 可伪造，假绑定比不绑更糟。
        # 真绑定等有服务端会话后：比对 rec["session_id"] 与登录态，仍不把 sid 放进 body。
        r = execute(
            tools_dir, rec["tool"], rec["params"], confirmed=True,
            scripts_dir=scripts_dir, log_path=log_path,
        )
        payload = _result_payload(r)
        payload["confirmed"] = True
        db.insert_execution(payload)
        _raise_blocked(payload)
        return payload

    def _do_execute(name: str, params: dict, confirmed: bool):
        r = execute(
            tools_dir, name, params, confirmed=confirmed,
            scripts_dir=scripts_dir, log_path=log_path,
        )
        p = _result_payload(r)
        p["confirmed"] = confirmed
        db.insert_execution(p)
        return r

    def _worker(jid: str, name: str, params: dict, confirmed: bool):
        try:
            jobstore.emit(jid, "running")
            r = _do_execute(name, params, confirmed)
            payload = _result_payload(r)
            # 任务快照不带全文，避免轮询/SSE 灌上下文
            slim = {k: payload[k] for k in (
                "tool", "exit_code", "blocked", "stdout_len", "stdout_preview", "duration", "ts")}
            slim["status"] = "blocked" if r.blocked else "done"
            slim["stage"] = slim["status"]
            jobstore.finish(jid, slim, r.blocked)
        except Exception as e:  # 护栏：worker 死掉会让 job 永久卡 running
            jobstore.finish(jid, {"tool": name, "status": "blocked", "stage": "error",
                                  "error": str(e)[:200], "exit_code": -1}, "error")

    @app.post("/api/tools/{name}/run")
    def run_tool(name: str, body: RunBody, async_mode: bool = Query(False, alias="async")):
        name = _safe_name(name)
        try:
            tool = load_tool(tools_dir, name)
        except FileNotFoundError:
            raise HTTPException(404, f"工具未注册: {name}")
        risk = tool.get("risk") or "medium"
        confirmed = False
        if risk != "low":
            # medium/high 必须持 chat 签发的 token（params 绑定+一次性），自报 confirmed 已废除
            rec, err = tokmod.consume(body.token) if body.token else (None, "缺少确认 token")
            if err:
                raise HTTPException(403, f"medium/high 工具需确认 token（走对话签发）: {err}")
            if rec["tool"] != name:
                raise HTTPException(403, f"token 与工具不匹配: token={rec['tool']} 请求={name}")
            if rec.get("params") != body.params:
                raise HTTPException(403, "token 与参数不匹配（防篡改）")
            confirmed = True
        if async_mode:
            jid = jobstore.create(name, body.params)
            t = threading.Thread(
                target=_worker, args=(jid, name, body.params, confirmed), daemon=True)
            t.start()
            return JSONResponse(status_code=202, content={
                "job_id": jid,
                "status": "queued",
                "poll": f"/api/jobs/{jid}",
                "events": f"/api/jobs/{jid}/events",
                "poll_hint": "SSE 3s 无消息则每 2s GET poll",
            })
        r = _do_execute(name, body.params, confirmed)
        payload = _result_payload(r)
        _raise_blocked(payload)
        return payload

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        snap = jobstore.snapshot(job_id)
        if not snap:
            raise HTTPException(404, "任务不存在")
        return snap

    @app.get("/api/jobs/{job_id}/events")
    def job_events(job_id: str):
        if not jobstore.get(job_id):
            raise HTTPException(404, "任务不存在")

        def gen():
            sent = 0
            # 重放已有事件，再跟 ping，直到 done/blocked
            deadline = time.time() + 360
            while time.time() < deadline:
                job = jobstore.get(job_id)
                if not job:
                    yield _sse("error", {"reason": "gone"})
                    return
                evs = job["events"][sent:]
                for ev in evs:
                    # 只推 stage，不推 stdout
                    yield _sse("progress", {"stage": ev["stage"], "job_id": job_id})
                    sent += 1
                if job["status"] in ("done", "blocked"):
                    slim = job.get("result") or {}
                    yield _sse("done", {"job_id": job_id, **{k: slim.get(k) for k in (
                        "stage", "status", "blocked", "exit_code", "stdout_len", "stdout_preview")}})
                    return
                yield _sse("ping", {"t": int(time.time())})
                time.sleep(0.25)

        return StreamingResponse(
            gen(), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                     "Connection": "keep-alive"},
        )

    @app.get("/api/executions")
    def list_executions(limit: int = Query(20, ge=1, le=100)):
        recs = db.list_executions(limit)
        return {"count": len(recs), "executions": recs}

    @app.get("/api/executions/{exec_id}")
    def get_execution(exec_id: int):
        rec = db.get_execution(exec_id)
        if not rec:
            raise HTTPException(404, "执行记录不存在")
        return rec

    @app.get("/api/chat/history")
    def chat_history(session_id: str = "", limit: int = Query(20, ge=1, le=100)):
        recs = db.list_intent(session_id or None, limit)
        return {"count": len(recs), "history": recs}

    @app.delete("/api/chat/history")
    def clear_chat(session_id: str):
        """清空某会话的对话记录（UI 消息流）。执行/意图审计日志保留在库里。"""
        if not session_id:
            raise HTTPException(400, "缺少 session_id")
        n = db.clear_intent_session(session_id)
        return {"cleared": n, "session_id": session_id,
                "note": "对话已清空；执行日志与意图审计记录保留"}

    @app.get("/api/file")
    def read_artifact(path: str):
        """读取执行产物文本文件（供 UI 结果卡片内联展开）。只允许白名单根目录。"""
        if not path:
            raise HTTPException(400, "缺少 path")
        try:
            p = Path(path).resolve()
        except Exception:
            raise HTTPException(400, "非法路径")
        if not any(p == r or r in p.parents for r in file_roots):
            raise HTTPException(403, "路径不在允许范围内")
        if not p.is_file():
            raise HTTPException(404, "文件不存在")
        if p.stat().st_size > 2_000_000:
            raise HTTPException(413, "文件过大（>2MB）")
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            raise HTTPException(500, f"读取失败: {e}")
        return {"path": str(p), "name": p.name, "content": content, "size": p.stat().st_size}

    @app.get("/api/audit")
    def audit(parent: str = ""):
        """纯静态审计（只读源码，不执行）。只允许扫描 ROOT 下的目录。"""
        try:
            sys.path.insert(0, str(ROOT / "pipeline"))
            import audit_report as ar
            target = (audit_dir / parent).resolve() if parent else audit_dir.resolve()
            audit_root = audit_dir.resolve()
            if audit_root not in target.parents and target != audit_root:
                raise HTTPException(400, "路径越界")
            if not target.is_dir():
                raise HTTPException(404, "目录不存在")
            rows = ar.collect(target)
            if not rows:
                return {"target": str(target), "count": 0, "markdown": "", "credentials": 0,
                        "hardcoded": 0}
            md = ar.render(rows, target)
            cred = sum(len(r["credentials"]) for r in rows)
            hard = sum(len(r["hardcoded"]) for r in rows)
            return {"target": target.name, "count": len(rows), "markdown": md,
                    "credentials": cred, "hardcoded": hard}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(500, f"审计失败: {e}")

    @app.get("/api/demo")
    def demo_payload():
        """当面演示三步：审计 → 工具清单 → 预填一句口语。不做录屏。"""
        return {
            "title": "当面演示三步",
            "prefill": "把旧会话归档一下",
            "steps": [
                {"id": "audit", "tab": "audit", "title": "扫脚本出审计报告",
                 "hint": "点「扫描脚本目录」，只读源码不执行"},
                {"id": "tools", "tab": "tools", "title": "看已封装工具",
                 "hint": "low 风险可试跑；high 带锁不给模型触发"},
                {"id": "chat", "tab": "chat", "title": "自然语言跑真实任务",
                 "hint": "输入框已预填，点发送 → 确认卡 → 确认执行"},
            ],
        }

    @app.get("/demo")
    def demo_page():
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/ui/?demo=1")

    # 先静态前端（Vite 构建产物）挂在 /ui，/ 重定向
    static_dir = ROOT / "gateway" / "static"
    if static_dir.is_dir():
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import RedirectResponse, FileResponse

        @app.get("/")
        def _root():
            return RedirectResponse("/ui/")

        # index.html 不缓存（hash 文件名只保护 assets；html 若被缓存会一直引用旧 CSS/JS，
        # 表现为「改了 UI 看不到变化」）。assets 仍可长缓存。
        @app.get("/ui/")
        def ui_index():
            resp = FileResponse(static_dir / "index.html", media_type="text/html")
            resp.headers["Cache-Control"] = "no-cache, max-age=0"
            return resp

        app.mount("/ui", StaticFiles(directory=str(static_dir), html=True), name="ui")

    return app


app = create_app()
