#!/usr/bin/env python3
"""开源前脱敏：把真实凭据替换为占位符（保留代码结构，凭据值清零）。

铁律（老王 2026-12-19）：开源仓库绝不允许出现真实 cookie/API key。
处理对象：
  real_corpus2/bilibili_reply.py   —— 硬编码 SESSDATA/bili_jct/DedeUserID
  real_corpus2/shadowreaper-finance.py —— 硬编码 FINNHUB_API_KEY
  tools/bilibili_reply.yaml        —— audit_credentials 里的掩码值（len 指纹，一并清）
做法：占位符替换 + 追加 .env.example 说明，代码逻辑不动。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
replaced = []

# ---- bilibili_reply.py ----
p = ROOT / "real_corpus2" / "bilibili_reply.py"
s = p.read_text(encoding="utf-8")
new = re.sub(
    r'cookie_str = "[^"]+"',
    'cookie_str = os.environ.get("BILI_COOKIE", "")  # 从环境变量读取，勿硬编码（开源脱敏 2026-12-19）',
    s)
if new != s:
    # 确保 os 已导入
    if "import os" not in new:
        new = new.replace("import json", "import os\nimport json", 1)
    p.write_text(new, encoding="utf-8")
    replaced.append(str(p.relative_to(ROOT)))

# ---- shadowreaper-finance.py ----
p = ROOT / "real_corpus2" / "shadowreaper-finance.py"
s = p.read_text(encoding="utf-8")
new = re.sub(
    r'FINNHUB_API_KEY = "[^"]+"',
    'FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY", "")  # 从环境变量读取（开源脱敏 2026-12-19）',
    s)
if new != s:
    if "import os" not in new:
        new = new.replace("import ", "import os\nimport ", 1)
    p.write_text(new, encoding="utf-8")
    replaced.append(str(p.relative_to(ROOT)))

# ---- tools YAML 凭据指纹行 ----
for y in (ROOT / "tools").glob("*.yaml"):
    s = y.read_text(encoding="utf-8")
    if "audit_credentials" not in s:
        continue
    # 把 audit_credentials 下含凭据指纹（SESS/e4a9/d70d/L7/L8/L19）的行替换为脱敏说明
    lines = s.splitlines(keepends=True)
    changed = False
    for i, ln in enumerate(lines):
        if ln.strip().startswith("- '") and re.search(r"SESS|e4a9|d70d|L\d+\s+凭据", ln):
            indent = ln[: len(ln) - len(ln.lstrip())]
            lines[i] = indent + "- '(开源脱敏) 凭据已移至环境变量，见 .env.example'\n"
            changed = True
    if changed:
        y.write_text("".join(lines), encoding="utf-8")
        replaced.append(str(y.relative_to(ROOT)))

print("已脱敏文件：")
for f in replaced:
    print(" ", f)
