#!/usr/bin/env python3
"""LegacyBridge Phase 0 主入口。

用法:
  python run_pipeline.py <脚本或目录> [--batch] [--no-llm]

单脚本: 分析 → LLM 语义 → YAML 草稿 → 人工审查 → 落盘 tools/
目录:   --batch 批量分析全部可识别脚本，产出汇总报告（不逐个人审）
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import yaml as pyyaml

from detect import detect
from static_analyze import analyze
from llm_analyze import LLMClient
from generate import build_yaml, write_draft, review

ROOT = Path(__file__).parent.parent          # legacybridge/
CFG = pyyaml.safe_load((Path(__file__).parent / "config.yaml").read_text(encoding="utf-8"))


def process_one(path: Path, llm: LLMClient | None, review_mode: bool) -> dict:
    info = detect(path)
    rep = analyze(info)
    rep.stype = info.stype          # build_yaml 需要从报告上取类型/入口
    rep.entry = info.entry
    result = {"script": str(path), "type": info.stype,
              "static": {"params": rep.params, "deps": rep.deps[:20],
                         "side_effects": rep.side_effects,
                         "outputs": rep.outputs,
                         "hardcoded": rep.hardcoded[:10],
                         "credentials": rep.credentials},
              "llm": None, "draft": None, "review": None}

    if llm:
        snippet = path.read_text(encoding="utf-8", errors="replace")[:4000]
        lr = llm.analyze(json.dumps(result["static"], ensure_ascii=False), snippet)
        result["llm"] = {"available": lr.available, "error": lr.error}
        draft = lr.draft
    else:
        draft = None

    yaml_text = build_yaml(rep, draft, CFG["pipeline"])
    out = write_draft(yaml_text, ROOT / CFG["pipeline"]["output_dir"], rep.path.stem.lower())
    result["draft"] = str(out)

    if review_mode:
        status = review(out)
        result["review"] = status
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="脚本文件或目录")
    ap.add_argument("--batch", action="store_true", help="目录批量模式，不逐个人审")
    ap.add_argument("--no-llm", action="store_true", help="跳过 LLM，纯静态")
    args = ap.parse_args()

    target = Path(args.target)
    llm = None
    if not args.no_llm:
        llm = LLMClient(CFG["llm"])

    files = ([target] if target.is_file()
             else sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower()
                         in {".py", ".sh", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".xlsm"}))
    if not files:
        print("未找到可识别脚本"); sys.exit(1)

    results = []
    for f in files:
        print(f"\n--- 分析: {f} ---")
        try:
            results.append(process_one(f, llm, review_mode=not args.batch))
        except Exception as e:
            results.append({"script": str(f), "error": str(e)})

    report_path = ROOT / CFG["pipeline"]["logs_dir"] / "pipeline_report.json"
    report_path.parent.mkdir(exist_ok=True)
    report_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")
    ok = sum(1 for r in results if r.get("draft"))
    print(f"\n完成: {ok}/{len(results)} 产出草稿 | 报告: {report_path}")


if __name__ == "__main__":
    main()
