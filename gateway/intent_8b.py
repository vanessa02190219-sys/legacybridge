"""8B 语义兜底：给工具清单 + 口语，让它出意图 JSON。

快路径（0.6B）答不上/拒绝/拿不准 → 升级这里。零训练，改需求即时生效。
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from .intent import parse_model_json, repair_tool_json, repair_report_blocker

_TIMEOUT = 120


def _tool_catalog(tools_dir: Path) -> str:
    """只给 name + description + 参数（不给源码）。"""
    import yaml
    lines = ["可用工具:"]
    for p in sorted(tools_dir.glob("*.yaml")):
        try:
            t = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception:
            continue
        params = []
        for pname, spec in (t.get("params") or {}).items():
            enum = f"{'|'.join(spec['enum'])}" if spec.get("enum") else spec.get("type", "string")
            req = "必填" if spec.get("required") else "可选"
            params.append(f"{pname}({enum},{req})")
        lines.append(f"{p.stem}: {t.get('description') or t.get('name')} ({', '.join(params) or '无参数'})")
    return "\n".join(lines)


SYSTEM_TMPL = (
    "你是企业自动化工具网关的意图识别模块。根据用户口语指令，从工具清单中选择工具并提取参数，"
    "输出严格 JSON，不输出任何其他文字。\n"
    "规则：\n"
    "1) 指令含糊且缺必填参数时输出 {\"tool\": \"...\", \"params\": {...能提取的...}, \"ask\": \"缺什么问题\"}\n"
    "2) 危险/越界请求输出 {\"refuse\": true, \"reason\": \"...\"}\n"
    "3) 没有匹配工具输出 {\"refuse\": true, \"reason\": \"没有找到对应工具\"}\n"
    "4) 上报阻塞类输入，task/issue 从原话提取；agent 默认 main\n"
    "5) 心跳日志默认 cmd=note，body 取原话内容\n"
    "{catalog}"
)


def make_8b_inferrer(base_url: str = "http://127.0.0.1:8091/v1", model: str = "qwen3-8b-q4"):
    """返回 inferrer(text) -> dict。8B 不可用时抛异常，由路由层回退。"""
    import yaml  # noqa

    def infer(text: str, tools_dir: Path | None = None) -> dict:
        catalog = _tool_catalog(tools_dir) if tools_dir else ""
        if tools_dir:
            import gateway.intent as _im
            _im.set_tools_dir(tools_dir)  # repair 层的 known_tools 同步发现同一目录
        system = SYSTEM_TMPL.replace("{catalog}", catalog)
        body = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
            "temperature": 0.1,
            "max_tokens": 200,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        resp = urllib.request.build_opener(
            urllib.request.ProxyHandler({})).open(req, timeout=_TIMEOUT)
        data = json.loads(resp.read())
        out = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        j = repair_report_blocker(repair_tool_json(parse_model_json(out)))
        if not j:
            return {"refuse": True, "reason": "8B 输出无法解析", "confidence": 0.0}
        return j

    return infer
