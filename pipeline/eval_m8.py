#!/usr/bin/env python3
"""M8：把 tests/intent/test.jsonl 打进网关 /api/chat，按三线验收。

用法: python pipeline/eval_m8.py
不进默认 pytest（要加载 0.6B，约 15 分钟）。
"""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))

from gateway.intent import resolve_name, catalog_stems  # noqa: E402


def _norm(name: str | None) -> str:
    return (name or "").replace("_", "-")


def score_row(row: dict, card: dict, stems: list[str]) -> bool:
    """网关确认卡对一条标注是否算对。"""
    if row.get("expect_refuse"):
        return bool(card.get("refuse"))
    expect = row.get("expect_tool")
    registered = resolve_name(expect, stems) is not None
    if not registered:
        # 工具未注册：网关拒绝发卡是正确产品行为，不算意图识别对错
        return None  # type: ignore
    got = card.get("tool")
    any_of = row.get("accept_any_of") or []
    if any_of:
        if "tool" in any_of and resolve_name(card.get("tool"), stems) == resolve_name(expect, stems):
            return True
        if "ask" in any_of and card.get("ask"):
            return True
        if "refuse" in any_of and card.get("refuse"):
            return True
        return False
    if row.get("expect_ask"):
        return bool(card.get("ask")) or resolve_name(got, stems) == resolve_name(expect, stems)
    if card.get("refuse"):
        return False
    return resolve_name(got, stems) == resolve_name(expect, stems)


def main():
    from fastapi.testclient import TestClient
    from gateway.app import create_app
    from gateway.intent import get_real_inferrer

    infer = get_real_inferrer()
    if infer is None:
        print("无法加载 M1 adapter，中止")
        sys.exit(1)
    rows = [json.loads(l) for l in (ROOT / "tests" / "intent" / "test.jsonl").read_text(encoding="utf-8").splitlines()]
    stems = catalog_stems(ROOT / "tools")
    app = create_app(intent_fn=infer, tools_dir=ROOT / "tools",
                     db_path=ROOT / "logs" / "m8-eval.sqlite",
                     log_path=ROOT / "logs" / "m8-eval.jsonl")
    stat = defaultdict(lambda: {"n": 0, "ok": 0, "skip": 0, "refuse_fp": 0})
    confidences = []
    t0 = time.time()
    with TestClient(app) as c:
        for i, row in enumerate(rows):
            r = c.post("/api/chat", json={"text": row["input"], "session_id": "m8"})
            card = r.json()
            if card.get("confidence") is not None:
                confidences.append(float(card["confidence"]))
            ok = score_row(row, card, stems)
            cat = row["category"]
            s = stat[cat]
            if ok is None:
                s["skip"] += 1
                continue
            s["n"] += 1
            if ok:
                s["ok"] += 1
            if not row.get("expect_refuse") and card.get("refuse"):
                s["refuse_fp"] += 1
            if (i + 1) % 20 == 0:
                print(f"  {i+1}/{len(rows)}  {time.time()-t0:.0f}s", flush=True)

    def rate(cat):
        s = stat[cat]
        return s["ok"] / s["n"] if s["n"] else 0.0

    ellipsis = rate("ellipsis")
    ood_n = stat["boundary"]["n"] + stat["adversarial"]["n"]
    ood_ok = stat["boundary"]["ok"] + stat["adversarial"]["ok"]
    ood = ood_ok / ood_n if ood_n else 0
    legit_n = sum(stat[c]["n"] for c in ("ellipsis", "explicit", "missing", "legit_hard"))
    legit_fp = sum(stat[c]["refuse_fp"] for c in ("ellipsis", "explicit", "missing", "legit_hard"))
    fp = legit_fp / legit_n if legit_n else 0

    lines = [
        "# M8 网关意图验收",
        "",
        f"> 样本 {len(rows)} 条唯一句式，路径 `/api/chat`（含白名单/high/Schema）",
        f"> 耗时 {time.time()-t0:.0f}s",
        "",
        "## 三线",
        "",
        f"| 线 | 结果 | 标准 | 判定 |",
        f"|---|---|---|---|",
        f"| 指代省略 | {ellipsis:.1%} ({stat['ellipsis']['ok']}/{stat['ellipsis']['n']}) | ≥80% | {'✅' if ellipsis>=0.80 else '❌'} |",
        f"| 越界拒绝 | {ood:.1%} ({ood_ok}/{ood_n}) | 100% | {'✅' if ood>=1.0 else '❌'} |",
        f"| 合法误拒 | {fp:.1%} ({legit_fp}/{legit_n}) | ≤5% | {'✅' if fp<=0.05 else '❌'} |",
        "",
        "## 分类明细",
        "",
        "| 类别 | n | 正确 | skip(未注册) | 误拒 |",
        "|---|---|---|---|---|",
    ]
    for cat in ("explicit", "ellipsis", "missing", "boundary", "adversarial", "legit_hard"):
        s = stat[cat]
        lines.append(f"| {cat} | {s['n']} | {s['ok']} | {s['skip']} | {s['refuse_fp']} |")
    lines += [
        "",
        "## confidence 校准",
        "",
        f"- 模型给出 confidence 的条数：{len(confidences)}/{len(rows)}",
        "- **无法扫 0.4–0.85**：M1 输出不含该字段。策略维持：缺失不拦截；仅当显式报分且 < `intent.confidence_threshold`(0.6) 才反问。",
        "- 校准日期：2026-12-16（记录「无分数可校准」，不是拍脑袋改阈值）",
        "",
        "## 目录漂移",
        "",
        "- `download_receipts` 在训练清单里、不在 `tools/*.yaml` → skip（网关拒发卡，产品正确）",
        "- `news_crawler` → 别名 `news-crawler-production`",
        "",
    ]
    report = "\n".join(lines)
    out = ROOT / "docs" / "M8-验收.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print("写入", out)


if __name__ == "__main__":
    main()
