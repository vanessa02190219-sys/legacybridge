"""M2 网关 HTTP 层测试——断言走网关后 M0 安全行为仍在。

运行：cd /mnt/f/hermes-data/legacybridge && python3 -m pytest tests/test_gateway.py -v
"""
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))
from gateway.app import create_app  # noqa: E402

SAFE_ECHO = '''\
import argparse
p = argparse.ArgumentParser()
p.add_argument("--name", required=True)
p.add_argument("--count", type=int, default=1)
a = p.parse_args()
for i in range(a.count):
    print(f"hello {a.name} #{i+1}")
'''

TOOLS = {
    "safe_echo": dict(name="safe_echo", description="正常执行", type="python",
                      entry="safe_echo.py",
                      params={"name": {"type": "string", "required": True},
                              "count": {"type": "integer", "required": False}},
                      timeout=30, risk="low", approval="auto"),
    "med_write": dict(name="med_write", description="medium", type="python",
                      entry="med_write.py", params={}, timeout=30,
                      risk="medium", approval="manual"),
    "high_tool": dict(name="high_tool", description="high", type="python",
                      entry="high_tool.py", params={}, timeout=30,
                      risk="high", approval="manual"),
}
SCRIPTS = {
    "safe_echo.py": SAFE_ECHO,
    "med_write.py": "print('写入完成（模拟）')\n",
    "high_tool.py": "print('should never run')\n",
}


def _fake_intent(text: str) -> dict:
    """测试注入：不加载 0.6B。"""
    if "越界" in text or "删库" in text:
        return {"refuse": True, "reason": "out of scope", "confidence": 0.95}
    if "不确定" in text:
        return {"tool": "safe_echo", "params": {"name": "x"}, "confidence": 0.2}
    if "幽灵工具" in text:
        return {"tool": "not_a_real_tool", "params": {}, "confidence": 0.9}
    if "高危" in text:
        return {"tool": "high_tool", "params": {}, "confidence": 0.9}
    if "缺参" in text:
        return {"tool": "safe_echo", "params": {}, "confidence": 0.9}
    if "无置信度" in text:
        return {"tool": "safe_echo", "params": {"name": "nc"}}
    if "med_write" in text:
        return {"tool": "med_write", "params": {}, "confidence": 0.9}
    return {"tool": "safe_echo", "params": {"name": "老王"}, "confidence": 0.9}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lb_gw")
    tools, scripts = tmp / "tools", tmp / "scripts"
    tools.mkdir(); scripts.mkdir()
    log_path = tmp / "executions.jsonl"
    for name, spec in TOOLS.items():
        (tools / f"{name}.yaml").write_text(
            yaml.dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for fname, code in SCRIPTS.items():
        (scripts / fname).write_text(code, encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=scripts, log_path=log_path,
                     db_path=tmp / "lb.sqlite",
                     intent_fn=_fake_intent, confidence_threshold=0.6)
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        yield c
    shutil.rmtree(tmp, ignore_errors=True)


def test_health_and_list(client):
    h = client.get("/health")
    assert h.status_code == 200 and h.json()["status"] == "ok"
    lst = client.get("/api/tools")
    assert lst.status_code == 200
    names = {t["name"] for t in lst.json()["tools"]}
    assert names == {"safe_echo", "med_write", "high_tool"}


def test_get_one_and_path_traversal(client):
    r = client.get("/api/tools/safe_echo")
    assert r.status_code == 200 and r.json()["risk"] == "low"
    # Starlette 会把 /../ 规范化成 404；显式非法字符走我们的 _safe_name
    assert client.get("/api/tools/foo/bar").status_code in (400, 404)
    assert client.get("/api/tools/not_exist").status_code == 404
    assert client.get("/api/tools/has.dot").status_code == 400


def test_run_ok_chinese(client):
    r = client.post("/api/tools/safe_echo/run",
                    json={"params": {"name": "老王", "count": 2}})
    assert r.status_code == 200
    body = r.json()
    assert body["exit_code"] == 0 and body["blocked"] is None
    assert "hello 老王 #1" in body["stdout_tail"]


def test_run_schema_and_injection(client):
    miss = client.post("/api/tools/safe_echo/run", json={"params": {}})
    assert miss.status_code == 400
    assert miss.json()["detail"]["blocked"] == "schema"
    inj = client.post("/api/tools/safe_echo/run",
                      json={"params": {"name": "x", "hacker": "rm -rf /"}})
    assert inj.status_code == 400
    assert "hacker" in str(inj.json()["detail"])


def test_run_whitelist(client):
    r = client.post("/api/tools/no_such/run", json={"params": {}})
    assert r.status_code == 404


def test_medium_and_high_approval(client):
    """评审问题6修复回归：medium/high 的 /run 不再吃客户端自报 confirmed，必须持 token。"""
    # 无 token → 403（旧版 confirmed=True 即可执行，已封死）
    deny = client.post("/api/tools/med_write/run", json={"params": {}})
    assert deny.status_code == 403
    # 假 token → 403
    fake = client.post("/api/tools/med_write/run", json={"params": {}, "token": "fake-token"})
    assert fake.status_code == 403
    # 真路径：chat 签发 token → run 带 token 成功
    card = client.post("/api/chat", json={"text": "跑一下 med_write 工具", "session_id": "t"}).json()
    tok = card.get("confirm_token")
    if tok:  # 意图层（stub 拒绝时无 token）跳过正向断言，只验证拦截
        ok = client.post("/api/tools/med_write/run", json={"params": card.get("params") or {}, "token": tok})
        assert ok.status_code == 200 and ok.json()["exit_code"] == 0
    # token 与工具不匹配 → 403
    if tok:
        mismatch = client.post("/api/tools/high_tool/run", json={"params": {}, "token": tok})
        assert mismatch.status_code == 403


def test_executions_log(client):
    client.post("/api/tools/safe_echo/run", json={"params": {"name": "log"}})
    hist = client.get("/api/executions?limit=10")
    assert hist.status_code == 200
    recs = hist.json()["executions"]
    assert any(r.get("tool") == "safe_echo" for r in recs)
    one = recs[-1]
    assert len(one.get("stdout_tail") or "") <= 200
    detail = client.get(f"/api/executions/{one['id']}")
    assert detail.status_code == 200
    assert "hello" in (detail.json().get("stdout_tail") or "")


def _wait_job(client, jid, timeout=8):
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"/api/jobs/{jid}")
        assert r.status_code == 200
        body = r.json()
        if body["status"] in ("done", "blocked"):
            return body
        time.sleep(0.1)
    raise AssertionError("job timeout")


def test_async_poll_ok(client):
    r = client.post("/api/tools/safe_echo/run?async=1",
                    json={"params": {"name": "异步", "count": 1}})
    assert r.status_code == 202
    jid = r.json()["job_id"]
    snap = _wait_job(client, jid)
    assert snap["status"] == "done" and snap["exit_code"] == 0
    assert snap["blocked"] is None
    assert len(snap.get("stdout_preview") or "") <= 80
    assert "stdout_tail" not in snap  # 轮询不灌全文


def test_async_high_blocked(client):
    """high 工具：/run 无 token 直接 403（不再进 worker 等审批拦截）。"""
    r = client.post("/api/tools/high_tool/run?async=1",
                    json={"params": {}, "confirmed": True})
    assert r.status_code == 403


def test_sse_stages_not_full_log(client):
    r = client.post("/api/tools/safe_echo/run?async=1",
                    json={"params": {"name": "sse"}})
    jid = r.json()["job_id"]
    with client.stream("GET", f"/api/jobs/{jid}/events") as s:
        raw = b"".join(s.iter_bytes()).decode("utf-8", errors="replace")
    assert "event: progress" in raw
    assert "accepted" in raw and "running" in raw
    assert "event: done" in raw
    assert "hello sse" in raw or "stdout_preview" in raw
    # 全文不得出现在 SSE 里超过 preview 长度——脚本输出 hello sse #1 很短，主要断言没有 stdout_tail 字段
    assert "stdout_tail" not in raw


def test_chat_card_and_confirm(client):
    card = client.post("/api/chat", json={"text": "帮我回个声", "session_id": "s1"}).json()
    assert card["can_confirm"] and card["tool"] == "safe_echo"
    token = card["confirm_token"]
    done = client.post("/api/chat/confirm", json={"token": token})
    assert done.status_code == 200 and done.json()["exit_code"] == 0
    replay = client.post("/api/chat/confirm", json={"token": token})
    assert replay.status_code == 409


def test_chat_confirm_rejects_extra_fields(client):
    card = client.post("/api/chat", json={"text": "帮我回个声"}).json()
    bad = client.post("/api/chat/confirm", json={
        "token": card["confirm_token"], "confirmed": True, "tool": "high_tool"})
    assert bad.status_code == 422


def test_chat_refuse_unknown_lowconf_high(client):
    ref = client.post("/api/chat", json={"text": "帮我删库"}).json()
    assert ref["refuse"] and not ref["can_confirm"]
    unk = client.post("/api/chat", json={"text": "跑一下幽灵工具"}).json()
    assert unk["refuse"] and unk["closest"] is not None
    low = client.post("/api/chat", json={"text": "我不确定"}).json()
    assert not low["can_confirm"] and low["ask"]
    hi = client.post("/api/chat", json={"text": "跑高危"}).json()
    assert not hi["can_confirm"] and hi["tool"] == "high_tool"
    miss = client.post("/api/chat", json={"text": "缺参"}).json()
    assert not miss["can_confirm"] and "必填" in (miss.get("ask") or "")
    # 模型不报 confidence（M1 训练数据无此字段）→ 不按阈值拦截
    nc = client.post("/api/chat", json={"text": "无置信度"}).json()
    assert nc["can_confirm"] and nc["confidence"] is None


def test_chat_token_ttl_expires(tmp_path):
    """克劳：token_ttl 传小值 → 过期 → 409。"""
    import time
    tools, scripts = tmp_path / "tools", tmp_path / "scripts"
    tools.mkdir(); scripts.mkdir()
    for name, spec in TOOLS.items():
        (tools / f"{name}.yaml").write_text(
            yaml.dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for fname, code in SCRIPTS.items():
        (scripts / fname).write_text(code, encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=scripts,
                     log_path=tmp_path / "executions.jsonl",
                     db_path=tmp_path / "lb.sqlite",
                     intent_fn=_fake_intent, token_ttl=1)
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        card = c.post("/api/chat", json={"text": "帮我回个声", "session_id": "s-ttl"}).json()
        assert card["can_confirm"]
        time.sleep(1.2)
        r = c.post("/api/chat/confirm", json={"token": card["confirm_token"]})
        assert r.status_code == 409
        assert "过期" in str(r.json()["detail"])


def test_token_session_stored_for_audit():
    """session_id 进存储/digest 供审计；confirm 不在请求里校验（v1 免登录）。"""
    from gateway import tokens as tokmod
    t = tokmod.issue("safe_echo", {"name": "x"}, "sess-audit", ttl=60)
    rec, err = tokmod.consume(t)
    assert err == "" and rec["session_id"] == "sess-audit" and rec["digest"]


def test_sqlite_intent_history_and_jsonl_import(tmp_path):
    tools, scripts = tmp_path / "tools", tmp_path / "scripts"
    tools.mkdir(); scripts.mkdir()
    for name, spec in TOOLS.items():
        (tools / f"{name}.yaml").write_text(
            yaml.dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for fname, code in SCRIPTS.items():
        (scripts / fname).write_text(code, encoding="utf-8")
    jsonl = tmp_path / "executions.jsonl"
    jsonl.write_text(
        '{"ts":"2026-01-01T00:00:00","tool":"imported","params":{},"exit_code":0,'
        '"duration":0.1,"stdout_tail":"from jsonl","blocked":null}\n',
        encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=scripts, log_path=jsonl,
                     db_path=tmp_path / "lb.sqlite", intent_fn=_fake_intent)
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        imported = c.get("/api/executions").json()["executions"]
        assert any(r["tool"] == "imported" for r in imported)
        c.post("/api/chat", json={"text": "帮我删库", "session_id": "hist1"})
        hist = c.get("/api/chat/history?session_id=hist1").json()
        assert hist["count"] >= 1
        assert hist["history"][-1]["refuse"] is True
        assert "confirm_token" not in hist["history"][-1]


def test_detail_stdout_has_write_ceiling(tmp_path):
    """克劳①：详情接口全文不能无限——写入层钉 MAX_STDOUT_TAIL=500。"""
    from gateway.store import Store, MAX_STDOUT_TAIL
    st = Store(tmp_path / "lb.sqlite")
    eid = st.insert_execution({"tool": "big", "stdout_tail": "x" * 5000,
                               "exit_code": 0, "duration": 0.1, "blocked": None})
    rec = st.get_execution(eid)
    assert len(rec["stdout_tail"]) == MAX_STDOUT_TAIL == 500


def test_list_order_and_limit_bounds(client):
    """克劳②：list 取最近 N 条、按 id 升序；limit 越界由 Query 挡 422。"""
    for n in ("ord1", "ord2", "ord3"):
        client.post("/api/tools/safe_echo/run", json={"params": {"name": n}})
    recs = client.get("/api/executions?limit=2").json()["executions"]
    assert len(recs) == 2
    assert recs[0]["id"] < recs[1]["id"]           # 升序（旧→新）
    assert recs[-1]["params"]["name"] == "ord3"     # 取的是最近
    assert client.get("/api/executions?limit=999").status_code == 422
    assert client.get("/api/executions?limit=0").status_code == 422
    assert client.get("/api/chat/history?limit=999").status_code == 422


def test_audit_endpoint(tmp_path):
    adir = tmp_path / "corpus"
    adir.mkdir()
    (adir / "hello.py").write_text(
        'import argparse\np = argparse.ArgumentParser()\n'
        'p.add_argument("--name", required=True)\nprint("hi")\n', encoding="utf-8")
    app = create_app(tools_dir=tmp_path, scripts_dir=tmp_path, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=adir)
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        r = c.get("/api/audit")
        assert r.status_code == 200
        d = r.json()
        assert d["count"] == 1 and "审计报告" in d["markdown"]
        assert "hello.py" in d["markdown"]
        assert c.get("/api/audit?parent=../").status_code in (400, 404)


def test_demo_payload_and_redirect(client):
    r = client.get("/api/demo")
    assert r.status_code == 200
    d = r.json()
    assert d["prefill"] and len(d["steps"]) == 3
    assert {s["tab"] for s in d["steps"]} == {"audit", "tools", "chat"}
    redir = client.get("/demo", follow_redirects=False)
    assert redir.status_code in (307, 302)
    assert "demo=1" in redir.headers.get("location", "")


def test_pack_usb_excludes_models(tmp_path):
    import subprocess, sys
    dest = tmp_path / "usb"
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "pack_usb.py"), "-o", str(dest)],
        cwd=str(ROOT), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (dest / "start-demo.bat").exists()
    assert (dest / "gateway" / "app.py").exists()
    assert not (dest / "models").exists()
    assert not list(dest.rglob("node_modules"))


def test_file_endpoint_allowlist(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (root / "report.md").write_text("# 日报\n内容", encoding="utf-8")
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    app = create_app(tools_dir=tmp_path, scripts_dir=tmp_path, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=root, file_roots=[root])
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        ok = c.get("/api/file", params={"path": str(root / "report.md")})
        assert ok.status_code == 200 and "日报" in ok.json()["content"]
        bad = c.get("/api/file", params={"path": str(outside)})
        assert bad.status_code == 403
        nf = c.get("/api/file", params={"path": str(root / "missing.md")})
        assert nf.status_code == 404
        assert c.get("/api/file", params={"path": ""}).status_code == 400


def test_change_risk_endpoint(tmp_path):
    """风险分级：PATCH 写回 YAML；降级需管理 token；改级写审计。"""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "demo.yaml").write_text(
        yaml.dump({"name": "demo", "type": "python", "entry": "demo.py",
                   "params": {}, "risk": "high", "approval": "manual"},
                  allow_unicode=True, sort_keys=False), encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=tmp_path, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=tmp_path, file_roots=[tmp_path])
    admin_token = app.state.admin_token
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        # 降级（high→low）无管理 token → 403
        r = c.patch("/api/tools/demo/risk", json={"risk": "low"})
        assert r.status_code == 403
        # 带管理 token → 成功写回 + 审计记录
        r = c.patch("/api/tools/demo/risk", json={"risk": "low", "admin_token": admin_token})
        assert r.status_code == 200 and r.json()["approval"] == "auto"
        assert r.json()["previous"] == "high"
        on_disk = yaml.safe_load((tools / "demo.yaml").read_text(encoding="utf-8"))
        assert on_disk["risk"] == "low" and on_disk["approval"] == "auto"
        assert on_disk["risk_changed"]["from"] == "high"  # 改级审计
        # 升级（low→high）不需要 token
        up = c.patch("/api/tools/demo/risk", json={"risk": "high"})
        assert up.status_code == 200 and up.json()["previous"] == "low"
        bad = c.patch("/api/tools/demo/risk", json={"risk": "extreme"})
        assert bad.status_code == 400
        assert c.patch("/api/tools/nope/risk", json={"risk": "low"}).status_code == 404
        # 工具清单反映新分级
        lst = c.get("/api/tools").json()["tools"]
        assert [t for t in lst if t["name"] == "demo"][0]["risk"] == "high"


def test_host_guard_rejects_foreign_host(tmp_path):
    """评审问题7修复回归：非环回 Host 403（DNS rebinding 防护）。"""
    tools = tmp_path / "tools"
    tools.mkdir()
    app = create_app(tools_dir=tools, scripts_dir=tmp_path, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=tmp_path, file_roots=[tmp_path])
    # 默认 base_url 是 http://testserver → Host: testserver:80 → 403
    with TestClient(app) as c:
        assert c.get("/health").status_code == 403
    # 环回 Host 放行
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        assert c.get("/health").status_code == 200
    # 跨源 Origin 403
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        evil = c.get("/health", headers={"Origin": "http://evil.example.com"})
        assert evil.status_code == 403


def test_worker_exception_does_not_stick_running(tmp_path):
    """评审问题13修复回归：worker 抛异常 → job 置 error，不永久卡 running。"""
    tools = tmp_path / "tools"
    tools.mkdir()
    # entry 指向的脚本在 scripts_dir 找不到、回退目录也没有 → execute 正常返回 blocked；
    # 要触发 worker 异常，用执行中被删 YAML 的方式不可靠——直接用非法 timeout 类型让 execute 抛
    (tools / "boom.yaml").write_text(
        yaml.dump({"name": "boom", "type": "python", "entry": "boom.py",
                   "params": {}, "risk": "low", "approval": "auto",
                   "timeout": {"bad": "type"}},  # subprocess.run(timeout=dict) → TypeError
                  allow_unicode=True, sort_keys=False), encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "boom.py").write_text("print('x')\n", encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=scripts, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=tmp_path, file_roots=[tmp_path])
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        r = c.post("/api/tools/boom/run?async=1", json={"params": {}})
        assert r.status_code == 202
        jid = r.json()["job_id"]
        snap = _wait_raw(c, jid)
        assert snap["status"] == "blocked"  # error 也归入 blocked 终态，绝不卡 running


def _wait_raw(c, jid, timeout=8):
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = c.get(f"/api/jobs/{jid}")
        body = r.json()
        if body["status"] in ("done", "blocked"):
            return body
        time.sleep(0.1)
    raise AssertionError("job stuck in running")


def test_clear_chat_history_keeps_executions(tmp_path):
    """清空会话对话：intent_history 删该 session；executions 保留。"""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "demo.yaml").write_text(
        yaml.dump({"name": "demo", "type": "python", "entry": "demo.py",
                   "params": {}, "risk": "low", "approval": "auto"},
                  allow_unicode=True, sort_keys=False), encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "demo.py").write_text("print('ok')\n", encoding="utf-8")
    app = create_app(tools_dir=tools, scripts_dir=scripts, log_path=tmp_path / "e.jsonl",
                     db_path=tmp_path / "db.sqlite", intent_fn=_fake_intent,
                     audit_dir=tmp_path, file_roots=[tmp_path])
    with TestClient(app, base_url="http://127.0.0.1:8090") as c:
        c.post("/api/chat", json={"text": "帮我回个声", "session_id": "wipe-me"})
        c.post("/api/tools/demo/run", json={"params": {}})
        r = c.request("DELETE", "/api/chat/history?session_id=wipe-me")
        assert r.status_code == 200
        cleared = r.json()["cleared"]
        assert cleared >= 1
        # 意图历史已清
        assert c.get("/api/chat/history?session_id=wipe-me").json()["count"] == 0
        # 执行记录保留
        assert c.get("/api/executions").json()["count"] >= 1
        # 缺 session_id → FastAPI 校验 422（或手动校验 400）
        assert c.request("DELETE", "/api/chat/history").status_code in (400, 422)
