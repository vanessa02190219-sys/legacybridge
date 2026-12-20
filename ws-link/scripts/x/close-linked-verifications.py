#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清仓联动：按标的代码匹配 pending/waiting 的验证类待办，自动结案。

Q-249 落地（2026-11-19 心跳）。治疗「标的没了但验证任务还挂着」→ 午夜验收判假欠债（案例 Q-225）。

用法：
  python3 scripts/system/close-linked-verifications.py --code 002245 \
      --price 10.56 --pnl -258 --date 2026-11-16 --reason "箱体低点未守住，止损正确"

  # 演练，不改文件
  python3 scripts/system/close-linked-verifications.py --code 002245 --dry-run

判定：
  · 待办 status ∈ {pending, waiting}
  · 待办文本（task/action/notes 等全字段）含 6 位代码
  · 文本含验证类关键词（验证/到期/首个验证日/验收/观察/盯）
  · --code 不在 CURRENT_HOLDINGS 的 holding 行里（标的确实已清仓）

结案写法：status=completed + resolution_detail 写入清仓价/盈亏/日期/理由/脚本名。
"""
import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
QUEUE = WS / "data/system/todo-queue.json"
HOLDINGS = WS / "memory/trading/holdings.md"
VERIFY_WORDS = ("验证", "到期", "首个验证日", "验收", "观察", "盯")

TZ = datetime.timezone(datetime.timedelta(hours=8))


def tasks_of(q):
    if isinstance(q, list):
        return q
    for k in ("tasks", "items"):
        if isinstance(q.get(k), list):
            return q[k]
    raise RuntimeError("无法定位 tasks 列表")


def set_tasks(q, tasks):
    if isinstance(q, list):
        return tasks
    q["tasks" if isinstance(q.get("tasks"), list) else "items"] = tasks
    return q


def still_holding(code):
    if not HOLDINGS.exists():
        return False
    txt = HOLDINGS.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<!--\s*CURRENT_HOLDINGS_START\s*-->(.*?)<!--\s*CURRENT_HOLDINGS_END\s*-->", txt, re.S)
    if not m:
        return False
    for line in m.group(1).split("\n"):
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5 or cells[0] != code:
            continue
        if cells[4].lower() in ("holding", "持仓"):
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True, help="6 位标的代码，如 002245")
    ap.add_argument("--price", default="", help="清仓价")
    ap.add_argument("--pnl", default="", help="已实现盈亏，如 -258")
    ap.add_argument("--date", default=datetime.datetime.now(TZ).strftime("%Y-%m-%d"))
    ap.add_argument("--reason", default="标的已清仓，验证对象不存在")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not re.fullmatch(r"\d{6}", args.code):
        print("RESULT=ERROR 代码必须是 6 位数字")
        return 2
    if still_holding(args.code):
        print(f"RESULT=ERROR {args.code} 仍在 CURRENT_HOLDINGS 的 holding 行，拒绝结案")
        return 2

    q = json.loads(QUEUE.read_text(encoding="utf-8"))
    tasks = tasks_of(q)
    hits = []
    for t in tasks:
        if str(t.get("status", "")).lower() not in ("pending", "waiting"):
            continue
        blob = json.dumps(t, ensure_ascii=False)
        if args.code not in blob:
            continue
        if not any(w in blob for w in VERIFY_WORDS):
            continue
        hits.append(t)

    if not hits:
        print(f"RESULT=OK 无匹配待办（code={args.code}）")
        return 0

    detail = (f"{args.date} 清仓 {args.code}"
              + (f" @{args.price}" if args.price else "")
              + (f"，已实现盈亏 {args.pnl} 元" if args.pnl else "")
              + f"。{args.reason}。验证对象已不存在 → 自动结案（close-linked-verifications.py，Q-249 机制）。")

    for t in hits:
        print(f"HIT {t.get('id')} | {str(t.get('task') or t.get('title'))[:60]}")
        if not args.dry_run:
            t["status"] = "completed"
            t["resolution_detail"] = detail
            t["resolved_at"] = datetime.datetime.now(TZ).isoformat(timespec="seconds")
            t["resolved_by"] = "heartbeat/close-linked-verifications.py (Q-249)"

    if args.dry_run:
        print(f"RESULT=DRYRUN hits={len(hits)}")
        return 0

    bak = QUEUE.with_suffix(".json.bak-" + datetime.datetime.now(TZ).strftime("%Y%m%d-%H%M") + "-q249")
    shutil.copy2(QUEUE, bak)
    QUEUE.write_text(json.dumps(set_tasks(q, tasks), ensure_ascii=False, indent=2), encoding="utf-8")

    chk = json.loads(QUEUE.read_text(encoding="utf-8"))
    done = {t.get("id") for t in tasks_of(chk) if t.get("status") == "completed"}
    ok = all(t.get("id") in done for t in hits)
    print(f"RESULT={'OK' if ok else 'FAIL'} closed={len(hits)} backup={bak.name}")
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
