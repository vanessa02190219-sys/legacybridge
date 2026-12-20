"""YAML 草稿生成 + 人工审查（确认/修改/拒绝）+ 注册产出。
审查是管线里不能省的一环：人只审参数与风险，不审代码。"""
from __future__ import annotations
import json
import re
from pathlib import Path

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# 零参数脚本的三种定性（静态启发式判断，人工审查可改）：
#   cron    —— 周期任务形态，UI 给"立即跑一次"按钮
#   trigger —— 事件驱动形态，UI 提示"由外部触发，勿手动跑"
#   batch   —— 单次批处理形态，UI 给"执行"按钮 + 结果展示
# 信号分三级：strong（结构性证据，1 条即定）/ weak（词汇线索，≥2 条不同词命中才算）/ freq（同一词高频出现也是证据，≥5 次）
_ZERO_SIGNALS = {
    "cron": {
        "strong": [r"\bsleep\s+\d+\s*(?:;|\n|$)", r"\bwhile\s+true\b", r"while\s*:\s*\n\s*time\.sleep"],
        "weak": [r"每[天日]|\bcron\b|\bcrontab\b|\bhourly\b|\bdaily\b",
                 r"\bcleanup\b|\b归档任务\b|\b备份任务\b|\brotate\b"],
        "freq": [r"\barchive\b", r"归档", r"清理"],
    },
    "trigger": {
        "strong": [r"\binotify\b", r"\bwatchdog\b", r"FileSystemEventHandler"],
        "weak": [r"\bmonitor\b|监听|轮询|\bpolling\b"],
        "freq": [r"\bwatch\b"],
    },
    "batch": {
        "strong": [r"def\s+main\s*\(", r"if\s+__name__\s*==\s*['\"]__main__['\"]"],
        "weak": [r"\bcrawl\b|\bspider\b|爬取|抓取|\bgenerate\b|\breport\b|生成"],
        "freq": [],
    },
}
_ZERO_PARAM_HINTS = {
    "cron": "周期任务：前端显示「立即执行一次」+ 最近运行记录，不做定时配置（定时归原 crontab 管）",
    "trigger": "事件驱动：前端显示状态卡片，禁用手动执行按钮",
    "batch": "单次批处理：前端显示「执行」按钮 + 结果预览",
}


def _classify_zero_param(static_rep) -> str:
    """零参数脚本定性。
    优先级：cron/trigger 的 strong（结构证据）> batch 的 strong（main 入口）>
    cron/trigger 的 weak≥2 / freq≥5。默认 batch。
    理由：有 main 入口且无循环的脚本是单次程序，词频不能翻案。"""
    try:
        text = static_rep.path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "batch"
    lowered = text.lower()
    # 第一层：结构性证据直接定性
    if any(re.search(p, lowered) for p in _ZERO_SIGNALS["cron"]["strong"]):
        return "cron"
    if any(re.search(p, lowered) for p in _ZERO_SIGNALS["trigger"]["strong"]):
        return "trigger"
    if any(re.search(p, lowered) for p in _ZERO_SIGNALS["batch"]["strong"]):
        return "batch"
    # 第二层：词汇/频次证据（此时无 main 入口，倾向于常驻形态）
    for kind in ("cron", "trigger"):
        sig = _ZERO_SIGNALS[kind]
        if sum(1 for p in sig["weak"] if re.search(p, lowered)) >= 2:
            return kind
        if any(len(re.findall(p, lowered)) >= 5 for p in sig["freq"]):
            return kind
    return "batch"

try:
    import yaml
except ImportError:  # 无 PyYAML 时用极简序列化兜底
    yaml = None


def build_yaml(static_rep, llm_draft: dict | None, run_cfg: dict) -> str:
    """合成最终 YAML 草稿。LLM 语义优先，静态层兜底。"""
    llm_name = (llm_draft or {}).get("name")
    if llm_name and not _NAME_RE.match(str(llm_name)):
        llm_name = None  # LLM 起的名不合规（如中文）→ 回退静态名
    name = llm_name or static_rep.path.stem.lower()
    desc = (llm_draft or {}).get("description") or f"自动封装: {static_rep.path.name}"
    stype = static_rep.stype
    entry = static_rep.entry
    risk = (llm_draft or {}).get("risk")
    if risk not in ("low", "medium", "high"):
        from static_analyze import classify_risk
        risk = classify_risk(static_rep.side_effects)

    # 参数：LLM 解释优先，合并静态候选
    llm_params = {p["name"]: p for p in (llm_draft or {}).get("params", [])}
    all_names = list(dict.fromkeys(
        [p["name"] for p in llm_params] + [p["name"] for p in static_rep.params]))
    params = {}
    for n in all_names:
        lp = llm_params.get(n)
        sp = next((p for p in static_rep.params if p["name"] == n), None)
        params[n] = {
            "type": (lp or sp or {}).get("type") or (lp or sp or {}).get("suggested_type") or "string",
            "required": bool((lp or sp or {}).get("required", False)),
            "description": (lp or {}).get("business_meaning")
                           or (sp or {}).get("help")
                           or f"来源: {(sp or {}).get('source', '未知')}",
        }
        if lp and lp.get("enum_suggestion"):
            params[n]["enum"] = lp["enum_suggestion"]

    tool = {
        "name": name,
        "description": desc,
        "type": static_rep.stype,
        "entry": static_rep.entry,
        "params": params,
        "timeout": run_cfg.get("default_timeout", 300),
        "risk": risk,
        "approval": "manual" if risk != "low" else "auto",
        "generated_by": "legacybridge-pipeline/phase0",
    }
    # 零参数脚本形态：invocation 定性 + 执行端根据它选 UI 和约束
    if not params:
        tool["invocation"] = _classify_zero_param(static_rep)
        tool["frontend_hint"] = _ZERO_PARAM_HINTS.get(tool["invocation"],
                                                      "一键运行按钮，无输入框")
    # 审计块：凭据硬编码是交付报告里必现的一条（值已掩码）
    creds = getattr(static_rep, "credentials", [])
    if creds:
        tool["audit_credentials"] = creds
        tool["audit_warning"] = f"发现 {len(creds)} 处凭据硬编码，接入前必须先移入环境变量/密钥库"
    return _dump(tool)


def _dump(tool: dict) -> str:
    if yaml:
        return yaml.dump(tool, allow_unicode=True, sort_keys=False)
    lines = [f"# {t}: {v}" for t, v in tool.items() if not isinstance(v, (dict, list))]
    return "\n".join(lines) + "\n"


def write_draft(yaml_text: str, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{name}.yaml"
    p.write_text(yaml_text, encoding="utf-8")
    return p


def review(draft_path: Path) -> str:
    """人工审查交互：a=通过 / e=编辑后通过 / r=拒绝。返回最终状态。"""
    print(f"\n{'='*60}\n草稿: {draft_path}\n{'='*60}")
    print(draft_path.read_text(encoding="utf-8"))
    while True:
        choice = input("审查 [a]通过 / [e]编辑后通过 / [r]拒绝: ").strip().lower()
        if choice == "a":
            return "approved"
        if choice == "e":
            print("请编辑文件后回车确认（保存修改到上述路径）...")
            input()
            return "approved-edited"
        if choice == "r":
            return "rejected"
        print("输入 a/e/r")
