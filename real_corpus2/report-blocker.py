#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[2026-11-20 新增] 专职 agent 上报「我解决不了的问题」

用户 2026-11-20 13:09 定：
  「autolearn 不光要扫描工作区，还要整理 agent 在执行过程中遇到的自己无法解决的问题，
    然后你负责解决 autolearn 边界以外搞不定的事情，审产出然后落盘」

本脚本是 agent → 克劳（main）的上报入口。

用法：
  python3 scripts/report-blocker.py \
    --agent data-analyst \
    --task "采集历史比对-日终" \
    --issue "期货数据源 8 个月未更新，无法比对" \
    --tried "读了 data/futures-heatmap/latest.json，mtime 是 2026-03-28" \
    --impact "比对报告第五节只能写缺口，无法给出变化量" \
    --suggestion "需要确认是否弃用该源，或修复采集器"

  # 查看自己上报过的
  python3 scripts/report-blocker.py --list --agent data-analyst

写入位置：<agent workspace>/data/system/state/fix-log.jsonl
         （AutoLearn 中枢会扫描这里，把阻塞项纳入整理）

设计：
  · 只追加，不改历史（与 fix-log 语义一致）
  · 字段结构化，便于中枢聚合
  · 不写修复动作 —— 那是克劳的事，agent 只报"卡在哪"
"""
import os
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(os.environ.get("LB_WORKSPACE", ".")) / ".openclaw"
TZ = timezone(timedelta(hours=8))

AGENT_WS = {
    "main": BASE / "workspace",
    "code-expert": BASE / "workspace-code-expert",
    "data-analyst": BASE / "workspace-data-analyst",
    "doc-writer": BASE / "workspace-doc-writer",
    "video-producer": BASE / "workspace-video-producer",
}


def fix_log_path(agent):
    ws = AGENT_WS.get(agent)
    if not ws:
        return None
    d = ws / "data/system/state"
    return d / "fix-log.jsonl"


def cmd_report(args):
    p = fix_log_path(args.agent)
    if p is None:
        print(f"RESULT=ERROR 未知 agent: {args.agent}（可选: {', '.join(AGENT_WS)}）")
        return 1
    p.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.now(TZ)
    rec = {
        "timestamp": now.isoformat(timespec="seconds"),
        "pattern_id": "agent-blocker",
        "agent": args.agent,
        "task": args.task,
        "detail": f"[{args.task}] {args.issue}",
        "reason": args.impact,
        "tried": args.tried,
        "suggestion": args.suggestion or "",
        "executor": f"agent:{args.agent}",
        "was_successful": False,
        "status": "open",
        "needs": "main",          # 明确指向：需要克劳接手
        "resolution": None,
    }
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("RESULT=OK 已上报")
    print(f"  文件: {p}")
    print(f"  agent={args.agent}  task={args.task}")
    print(f"  状态: open（等克劳处理）")
    return 0


def cmd_list(args):
    p = fix_log_path(args.agent)
    if p is None or not p.exists():
        print("RESULT=EMPTY 无记录")
        return 0
    rows = []
    for line in p.read_text(encoding="utf-8", errors="ignore").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("pattern_id") != "agent-blocker":
            continue
        rows.append(r)
    if not rows:
        print("RESULT=EMPTY 无上报记录")
        return 0
    open_rows = [r for r in rows if r.get("status") == "open"]
    print(f"=== {args.agent} 上报记录 {len(rows)} 条（open {len(open_rows)} 条）===")
    for r in rows[-20:]:
        st = r.get("status", "?")
        icon = "🟡" if st == "open" else "✅"
        print(f"{icon} {r.get('timestamp','')[:16]} [{r.get('task','')}]")
        print(f"     问题: {str(r.get('detail',''))[:90]}")
        if r.get("resolution"):
            print(f"     已解决: {str(r['resolution'])[:80]}")
    print("RESULT=OK")
    return 0


def main():
    ap = argparse.ArgumentParser(description="专职 agent 上报无法解决的问题")
    ap.add_argument("--agent", required=True, choices=list(AGENT_WS.keys()))
    ap.add_argument("--task", help="哪个任务里遇到的")
    ap.add_argument("--issue", help="问题是什么")
    ap.add_argument("--tried", help="你试过什么、查到什么")
    ap.add_argument("--impact", help="影响是什么（为什么干不下去）")
    ap.add_argument("--suggestion", default="", help="你的建议（可选）")
    ap.add_argument("--list", action="store_true", help="查看自己的上报记录")
    args = ap.parse_args()

    if args.list:
        return cmd_list(args)
    if not (args.task and args.issue and args.tried and args.impact):
        print("RESULT=ERROR 需要 --task / --issue / --tried / --impact 四项")
        return 1
    return cmd_report(args)


if __name__ == "__main__":
    sys.exit(main())
