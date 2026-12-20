"""静态启发式分析层——零 token 先跑一遍，产出候选参数/依赖/副作用。
LLM 层在此基础上补语义（命名解释、参数含义、风险评级）。
这一层独立存在的意义：即使模型不可用，管线也能产出可审查的草稿骨架。"""
from __future__ import annotations
import ast
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StaticReport:
    path: Path
    stype: str
    params: list[dict] = field(default_factory=list)     # {name, source, suggested_type, required}
    deps: list[str] = field(default_factory=list)        # imports / 外部依赖
    side_effects: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)     # 疑似产出物
    hardcoded: list[str] = field(default_factory=list)   # 疑似硬编码业务值（参数化候选）
    credentials: list[str] = field(default_factory=list) # 凭据/密钥硬编码（审计红线，只记类型和位置不记值）


# 各语言的 sys.argv / 参数读取模式
_ARG_PATTERNS = {
    "python": [
        (r"sys\.argv\[(\d+)\]", "argv"),
        (r"os\.environ(?:\.get)?[\(\[]\s*['\"](\w+)['\"]", "env"),
        (r"getenv\(['\"](\w+)['\"]", "env"),
        (r"click\.option|typer\.Option", "click/typer"),
    ],
    "shell": [
        (r"\$(\d+)", "positional"),
        (r"getopts", "getopts"),
        (r"\$\{?([A-Z_]{2,})\}?", "env/candidate"),
    ],
    "powershell": [
        (r"\$\{?(\w+)\}?\s*=\s*", "assignment-candidate"),
        (r"\$env:(\w+)", "env"),
        (r"\[([a-z]+)\]\s*\$(\w+)", "param-block-typed"),
    ],
    "batch": [
        (r"%(\d+)", "positional"),
    ],
}

_SIDE_EFFECT_PATTERNS = [
    (r"requests\.|urllib|httpx|curl|wget|Invoke-WebRequest", "网络请求"),
    (r"smtplib|sendmail|Send-MailMessage", "发邮件"),
    (r"(?:shutil\.(?:copy|move|copytree)|os\.remove|unlink|rm\s+-|del\s+/|Remove-Item|Copy-Item|New-Item|Set-Content)", "文件写/删"),
    (r"open\([^)]*['\"][wa]", "文件写入"),
    (r"subprocess|os\.system|Popen|&\s*\w+\.(?:exe|bat|ps1)", "调用外部程序"),
    (r"(?:mysql|psycopg|pymssql|sqlite3|cx_Oracle|sqlalchemy)", "数据库访问"),
    (r"win32com|xlwings|Excel\.Application", "操控 Office"),
]

_OUTPUT_PATTERNS = [
    (r"to_csv|to_excel|to_json|savefig|\.save\(|write\(", "文件输出"),
    (r"print\s*\(", "stdout"),
]

_HARDCODE_PATTERNS = [
    # 路径、IP、日期、公司名等疑似应参数化的硬编码
    (r"['\"](?:[A-Za-z]:)?[\\/](?:[\w .-]+[\\/]){1,}[\w .-]+['\"]", "硬编码路径"),
    (r"['\"]\d{4}[-/]\d{2}[-/]\d{2}['\"]", "硬编码日期"),
    (r"(?:https?://[\w.-]+)", "硬编码 URL"),
    (r"['\"](?:\d{1,3}\.){3}\d{1,3}['\"]", "硬编码 IP"),
]

# 凭据/密钥硬编码——审计报告的核心输出，独立于"应参数化"的普通硬编码
_CREDENTIAL_PATTERNS = [
    # 变量名以凭据词结尾（允许 _KEY/_STR/_PASS/_TOKEN 等后缀）
    (r"(?i)(?:cookie|sessdata|csrf|token|secret|passwd|password|pass|pwd|api[_-]?key|apikey|authorization|access[_-]?key|private[_-]?key)(?:_?(?:str|key|value|val|token|secret|passwd))?\s*[=:]\s*['\"]([^'\"]{8,})['\"]", "凭据/密钥"),
    # os.environ.get("TOKEN", "硬编码默认值") —— 默认值本身就是泄漏的凭据
    (r"getenv\(\s*['\"][A-Z0-9_]{3,}['\"]\s*,\s*['\"]([^'\"]{8,})['\"]", "环境变量默认值含凭据"),
    (r"environ\.get\(\s*['\"][A-Z0-9_]{3,}['\"]\s*,\s*['\"]([^'\"]{8,})['\"]", "环境变量默认值含凭据"),
    (r"(?i)(?:sessdata|bili_jct|dedeuserid)\s*=\s*([^;'\"\s]{8,})", "凭据键值对"),
    (r"(?i)(?:bearer\s+)[A-Za-z0-9_\-\.]{20,}", "Bearer Token"),
    (r"(?i)(?:aws_access_key_id|aws_secret_access_key)\s*[=:]\s*['\"]?[A-Z0-9]{16,}", "AWS 密钥"),
    (r"(?i)(?:ssh-rsa|ssh-ed25519)\s+[A-Za-z0-9+/]{100,}", "SSH 公钥"),  # 公钥低危，仅记录
    (r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", "私钥"),
    (r"(?i)(?:jdbc|mysql|postgres(?:ql)?)://[\w.]+:[\w]+@", "数据库连接串(含密码)"),
]

# 值形态排除：纯路径、纯变量引用（{VAR}）、纯占位符 —— 不是真凭据
_NOT_SECRET_RE = re.compile(r"^(?:[{]/|[A-Za-z]:[\\/]|/[\w.-]+/|\{[A-Za-z_]|\$\{?\w+|<[\w-]+>|xxx+$|your[_-])", re.I)


def analyze(info) -> StaticReport:
    """按类型分派。Phase 0 深度分析 python（AST），其余走正则。"""
    rep = StaticReport(path=info.path, stype=info.stype)
    try:
        text = info.path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        rep.side_effects.append(f"无法读取: {e}")
        return rep

    if info.stype == "python":
        _analyze_python(text, rep)
    for stype_pat in _ARG_PATTERNS:
        pass  # 分派在下方逐类型处理

    arg_pats = _ARG_PATTERNS.get(info.stype, [])
    for pat, source in arg_pats:
        for m in set(re.findall(pat, text)):
            rep.params.append(_mk_param(m, source))
    if info.stype == "shell":
        _denoise_shell(text, rep)

    for pat, label in _SIDE_EFFECT_PATTERNS:
        if re.search(pat, text):
            rep.side_effects.append(label)
    for pat, label in _OUTPUT_PATTERNS:
        if re.search(pat, text):
            rep.outputs.append(label)
    for pat, label in _HARDCODE_PATTERNS:
        # 过滤长文本误命中（如中文语料被路径正则抓到）：>80字符的丢弃
        rep.hardcoded.extend(v for v in _dedup(m.group(0) for m in re.finditer(pat, text))
                             if len(v) <= 80)
    rep.credentials = _scan_credentials(text)
    rep.params = _dedup_params(rep.params)
    return rep


def _scan_credentials(text: str) -> list[str]:
    """扫描凭据硬编码。只报告类型 + 行号 + 掩码后的前缀，绝不把明文记进报告。"""
    hits = []
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        for pat, label in _CREDENTIAL_PATTERNS:
            m = re.search(pat, line)
            if not m:
                continue
            raw = m.group(1) if m.groups() else m.group(0)
            if _NOT_SECRET_RE.match(raw.strip()):
                continue  # 路径/变量引用/占位符，不是真凭据
            hits.append(f"L{i} {label}: {_mask(raw)}")
            break  # 一行只报一次，避免重复
    return _dedup(hits)


def _mask(s: str) -> str:
    """掩码：保留前 4 位 + 定长星号（不暴露原始长度）。凭据明文不能进报告。"""
    s = s.strip()
    if len(s) <= 8:
        return "*" * 8
    return s[:4] + "*" * 8 + f" (len={len(s)})"


def _analyze_python(text: str, rep: StaticReport) -> None:
    """Python 用 AST 精确提取：imports、argparse 定义、环境变量、输出调用。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return  # 语法坏了留给 LLM 层说明
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            rep.deps.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            rep.deps.append(node.module)
        elif isinstance(node, ast.Call):
            fn = node.func
            name = getattr(fn, "attr", getattr(fn, "id", ""))
            # argparse 参数定义
            if name == "add_argument" and node.args:
                arg = node.args[0]
                pname = (arg.value if isinstance(arg, ast.Constant) else "?")
                ptype, required = "string", True
                help_text = ""
                for kw in node.keywords:
                    if kw.arg == "type" and hasattr(kw.value, "id"):
                        ptype = {"int": "integer", "float": "number"}.get(kw.value.id, "string")
                    if kw.arg == "default":
                        required = False  # 有默认值即非必填
                    if kw.arg == "action" and getattr(kw.value, "value", "") == "store_true":
                        ptype, required = "boolean", False
                    if kw.arg == "help" and isinstance(kw.value, ast.Constant):
                        help_text = str(kw.value.value)
                rep.params.append({"name": str(pname).lstrip("-"), "source": "argparse",
                                   "suggested_type": ptype, "required": required,
                                   "help": help_text})
            elif name == "getenv" and node.args and isinstance(node.args[0], ast.Constant):
                rep.params.append({"name": str(node.args[0].value), "source": "env",
                                   "suggested_type": "string", "required": False})


def _denoise_shell(text: str, rep: StaticReport) -> None:
    """脚本内 VAR=value 赋值的变量不是参数，从候选里剔除；
    系统环境变量（HOME/PATH/*PROXY 等）不是调用方该传的，剔除。"""
    assigned = set(re.findall(r"^\s*(?:local\s+|readonly\s+|export\s+)?([A-Z_]{2,})=", text, re.M))
    _SYSTEM_ENV = {"HOME", "PATH", "USER", "PWD", "SHELL", "LANG", "TERM",
                   "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy"}
    rep.params = [p for p in rep.params
                  if p["source"] != "env/candidate"
                  or (p["name"] not in assigned and p["name"] not in _SYSTEM_ENV)]


def _mk_param(m, source: str) -> dict:
    if isinstance(m, tuple):
        # param-block-typed: group(2) 是变量名；其余取第一组
        m = m[-1] if source == "param-block-typed" else (m[0] if m else "?")
    return {"name": str(m), "source": source, "suggested_type": "string",
            "required": source not in ("env", "assignment-candidate")}


def _dedup_params(params: list[dict]) -> list[dict]:
    seen, out = set(), []
    for p in params:
        key = (p["name"], p["source"])
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def classify_risk(side_effects: list[str]) -> str:
    """副作用 → 风险。禁止用单字「删」去匹配「文件写/删」——会把写日报打成 high。"""
    tags = set(side_effects)
    if "发邮件" in tags or "数据库访问" in tags:
        return "high"
    if "网络请求" in tags:
        return "high"
    if any("文件写" in t or "操控" in t for t in tags):
        return "medium"
    return "low"


def _dedup(items) -> list[str]:
    seen, out = set(), []
    for i in items:
        if i and i not in seen:
            seen.add(i)
            out.append(i)
    return out
