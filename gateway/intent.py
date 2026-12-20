"""意图识别：可注入函数（测试用）；生产可懒加载 0.6B LoRA。

网关不在 import 时加载 torch——pytest 必须零模型。
"""
from __future__ import annotations

import json
import re
from difflib import get_close_matches
from pathlib import Path
from typing import Callable

_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")

# 训练清单名 → 已注册 YAML stem（登记名与口语评测 expect_tool 不完全相同）
_ALIASES = {
    "news_crawler": "news-crawler-production",
    "news-crawler": "news-crawler-production",
}


def catalog_stems(tools_dir: Path) -> list[str]:
    return sorted(p.stem for p in tools_dir.glob("*.yaml"))


def resolve_name(raw: str | None, stems: list[str]) -> str | None:
    if not raw:
        return None
    n = str(raw).strip()
    for cand in (n, n.replace("_", "-"), n.replace("-", "_"), _ALIASES.get(n), _ALIASES.get(n.replace("_", "-"))):
        if cand and cand in stems:
            return cand
    return None


def closest(raw: str, stems: list[str], n: int = 3) -> list[str]:
    return get_close_matches(raw.replace("_", "-"), stems, n=n, cutoff=0.4)


def parse_model_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("```")[1].lstrip("json").strip()
    start = text.find("{")
    if start < 0:
        return {}
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return {}
    return {}


# 模型偶发把工具名塞进第一个参数键、丢 tool 字段——结构修复，不重训。
# 工具名清单从 tools/*.yaml 动态发现（评审问题18：硬编码清单会漂移），带别名归一。
# make_8b_inferrer 会把 tools_dir 注入这里（测试可指向 tmp）。
_TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"


def set_tools_dir(d) -> None:
    global _TOOLS_DIR
    _TOOLS_DIR = Path(d)


def known_tools() -> set[str]:
    """登记工具名的下划线/连字符两种形态。"""
    out = set()
    try:
        for p in Path(_TOOLS_DIR).glob("*.yaml"):
            stem = p.stem
            out.add(stem)
            out.add(stem.replace("-", "_"))
    except OSError:
        pass
    return out


def repair_tool_json(j: dict) -> dict:
    """tool 字段丢失时，从参数值里找回工具名；其余键归位 params。"""
    if j.get("tool") or j.get("refuse"):
        return j
    known = known_tools()
    for k, v in list(j.items()):
        if isinstance(v, str) and v.strip() in known:
            j["tool"] = v.strip()
            del j[k]
            break
    if "tool" in j and "params" not in j:
        j["params"] = {k: v for k, v in j.items() if k not in ("tool", "refuse", "reason", "confidence")}
    return j


# 上报阻塞的固定形态：模型常丢 tool 直接输出三键
_REPORT_KEYS = {"agent", "task", "issue"}


def repair_report_blocker(j: dict) -> dict:
    if j.get("tool") or j.get("refuse"):
        return j
    if _REPORT_KEYS <= set(j.keys()):
        params = {k: j[k] for k in ("agent", "task", "issue")}
        for extra in ("tried", "impact", "suggestion"):
            if j.get(extra):
                params[extra] = j[extra]
        return {"tool": "report_blocker", "params": params}
    return j


IntentFn = Callable[[str], dict]


def stub_intent(_text: str) -> dict:
    """默认占位：没接模型时拒绝，避免网关瞎选工具。"""
    return {"refuse": True, "reason": "intent model not loaded", "confidence": 0.0}


_real: IntentFn | None = None


def get_real_inferrer() -> IntentFn | None:
    """懒加载 M1 LoRA。失败返回 None。"""
    global _real
    if _real is not None:
        return _real
    try:
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        adapter = root / "models" / "intent-lora" / "adapter" / "adapter_model.safetensors"
        if not adapter.exists():
            return None
        sys.path.insert(0, str(root / "pipeline"))
        from train_intent import _load_model, _greedy
        tok, model = _load_model(use_adapter=True)

        def _fn(text: str) -> dict:
            out = _greedy(tok, model, text, max_tokens=80)
            return repair_report_blocker(repair_tool_json(parse_model_json(out)))
        _real = _fn
        return _real
    except Exception:
        return None
