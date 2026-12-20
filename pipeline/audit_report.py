#!/usr/bin/env python3
"""LegacyBridge 脚本资产审计报告生成器。

用法:
  python audit_report.py <脚本目录> [-o report.md]

产出：不要跑 LLM（纯静态，几秒）——审计报告是售前敲门的独立交付物：
  1. 清单：每个脚本类型/参数数/风险等级
  2. 凭据硬编码清单（红线，值已掩码）
  3. 硬编码业务值（参数化候选）
  4. 不可封装清单（零参数/依赖人肉判断）
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from detect import detect, TYPES
from static_analyze import analyze, classify_risk

EXTS = {e for exts, _ in TYPES.values() for e in exts}


def collect(root: Path) -> list[dict]:
    rows = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in EXTS:
            continue
        info = detect(p)
        rep = analyze(info)
        risk = classify_risk(rep.side_effects)
        rows.append({
            "name": p.relative_to(root).as_posix(),
            "type": info.stype,
            "params": rep.params,
            "risk": risk,
            "side_effects": rep.side_effects,
            "hardcoded": rep.hardcoded,
            "credentials": rep.credentials,
            "deps": rep.deps,
        })
    return rows


def render(rows: list[dict], root: Path) -> str:
    n = len(rows)
    zeros = [r for r in rows if not r["params"]]
    cred_rows = [r for r in rows if r["credentials"]]
    hard_rows = [r for r in rows if r["hardcoded"]]
    high = [r for r in rows if r["risk"] == "high"]

    L = []
    L.append(f"# 脚本资产审计报告\n")
    L.append(f"> 目录：`{root}`　脚本数：**{n}**　生成：LegacyBridge 静态审计（零 AI 调用，源码不出本机）\n")

    L.append("## 一、总览\n")
    L.append("| 指标 | 数量 | 含义 |")
    L.append("|---|---|---|")
    L.append(f"| 脚本总数 | {n} | 可识别的自动化资产 |")
    cred_total = sum(len(r["credentials"]) for r in rows)
    L.append(f"| 🔴 **凭据硬编码** | **{cred_total}** 处 / {len(cred_rows)} 个脚本 | 值直接写在源码里，必须移入密钥库 |")
    L.append(f"| 🟡 硬编码业务值 | {len(hard_rows)} | 路径/URL/IP/日期写死，是参数化候选 |")
    L.append(f"| ⚪ 零参数脚本 | {len(zeros)} | 数据全写死，无法参数化，只能原样执行或重写 |")
    L.append(f"| 🟠 高风险脚本 | {len(high)} | 含网络/邮件/数据库/删除操作 |")
    L.append("")

    if cred_rows:
        L.append("## 二、🔴 凭据硬编码（第一优先修复）\n")
        L.append("> 以下值已掩码。这些脚本一旦泄露或离职交接，等同于交出账号。\n")
        L.append("| 脚本 | 位置 | 类型 |")
        L.append("|---|---|---|")
        for r in cred_rows:
            for c in r["credentials"]:
                loc, _, rest = c.partition(" ")
                L.append(f"| `{r['name']}` | {loc} | {rest} |")
        L.append("")

    L.append("## 三、脚本清单\n")
    L.append("| 脚本 | 类型 | 参数数 | 风险 | 副作用 |")
    L.append("|---|---|---|---|---|")
    for r in rows:
        eff = "、".join(r["side_effects"]) or "无"
        L.append(f"| `{r['name']}` | {r['type']} | {len(r['params'])} | {r['risk']} | {eff} |")
    L.append("")

    if zeros:
        L.append("## 四、⚠️ 零参数脚本（封装形态受限）\n")
        L.append("> 这些脚本的输入全部写死在源码里。它们**不能被参数化成工具**，只能「原样执行」或「重写」。")
        L.append("> 与客户沟通时要明确这一点，避免承诺无法交付的可配置性。\n")
        for r in zeros:
            h = "、".join(r["hardcoded"][:3]) or "—"
            L.append(f"- `{r['name']}`　类：{r['type']}　硬编码示例：{h}")
        L.append("")

    if hard_rows:
        L.append("## 五、🟡 硬编码业务值（参数化候选）\n")
        L.append("| 脚本 | 硬编码值 |")
        L.append("|---|---|")
        for r in hard_rows:
            vals = "；".join(r["hardcoded"][:5])
            L.append(f"| `{r['name']}` | {vals} |")
        L.append("")

    L.append("---\n")
    L.append("_本报告由 LegacyBridge 静态分析生成：只读源码，不执行、不联网、不上传。_")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args()
    root = Path(args.target)
    rows = collect(root)
    if not rows:
        print("未找到可识别脚本"); sys.exit(1)
    md = render(rows, root)
    out = Path(args.output) if args.output else Path("logs") / f"audit-{root.name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(f"审计完成：{len(rows)} 个脚本 → {out}")
    cred = sum(len(r["credentials"]) for r in rows)
    print(f"  凭据硬编码 {cred} 处｜零参数 {sum(1 for r in rows if not r['params'])} 个")


if __name__ == "__main__":
    main()
