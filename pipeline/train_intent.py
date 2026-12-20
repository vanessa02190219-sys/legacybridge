#!/usr/bin/env python3
"""LegacyBridge 意图层微调 — Qwen3-0.6B LoRA（奥托经验迁移版）。

分工架构：
  Qwen3-0.6B + LoRA = 意图识别专用（本脚本训练）—— 短指令→工具名+参数，CPU 可训
  Qwen3-8B（llama.cpp，已部署）= 语义分析（脚本封装管线），不参与本训练

奥托经验落地（skill small-model-lora-evolution）：
  - 陷阱#2：GGUF 不支持 finetune → 用 HF safetensors 基座训练，训完再转 GGUF
  - 陷阱#29：评测 do_sample=False 确定性解码
  - #6/#12：test.jsonl 300 条永不入训练（评测集隔离）
  - #27：评分按类别分维度统计，单维度才可判别
  - #24b：拒绝话术不复述危险组合词（避开自己的过滤器——本任务无过滤器但保持习惯）
  - 低 rank（r=8）防过拟合小模型；epochs=3；system prompt 不进训练文本（防泄漏 #4）

用法:
  python train_intent.py --download          # 首次：下载基座
  python train_intent.py --train             # LoRA 训练
  python train_intent.py --eval              # test 300 条确定性评测
  python train_intent.py --eval-baseline     # 未微调基座评测（对照）
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA = ROOT / "tests" / "intent"
OUT = ROOT / "models" / "intent-lora"
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

BASE = "Qwen/Qwen3-0.6B"

INTENT_SYSTEM = (
    "你是企业自动化工具网关的意图识别模块。"
    "根据用户口语指令，从工具清单中选择工具并提取参数，输出严格 JSON。"
    "规则：1)指令含糊时反问缺失参数(ask字段)；2)越界/危险请求输出 {\"refuse\": true}；"
    "3)不确定工具时输出 {\"refuse\": true, \"reason\": \"no matching tool\"}。"
)

TOOL_LIST = """可用工具:
download_receipts: 下载银行回单 (company: A公司|B公司|C公司, month: YYYY-MM)
close_linked_verifications: 清仓后结案验证 (code: 标的代码, price: 价格)
financial_digest: 生成金融数据日报 (无参数)
news_crawler: 爬取同花顺新闻 (无参数)
session_archive: 归档旧会话文件 (无参数)
session_cleanup: 清理过期会话 (无参数)
heartbeat_log: 追加心跳日志 (cmd: begin|check|action|note|end, body: 日志内容)
bilibili_reply: 发送B站评论回复 (无参数)
shadowreaper_finance: 采集全球金融行情 (无参数)
world_cup_predictor: 更新世界杯Elo预测 (无参数)
report_blocker: 上报任务阻塞 (agent: 上报人, task: 任务名, issue: 问题)"""


def build_prompt(user_input: str) -> str:
    """推理时的完整 prompt（训练/评测共用同一格式，保证一致性）。"""
    return (
        f"<|im_start|>system\n{INTENT_SYSTEM}\n\n{TOOL_LIST}<|im_end|>\n"
        f"<|im_start|>user\n{user_input}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )


def expected_output(row: dict) -> str:
    """从测试集标注生成期望的 assistant 输出。"""
    if row.get("expect_refuse"):
        return json.dumps({"refuse": True, "reason": "out of scope"}, ensure_ascii=False)
    if row.get("expect_ask"):
        return json.dumps({"tool": row["expect_tool"], "params": {},
                           "ask": "请提供缺失的参数"}, ensure_ascii=False)
    return json.dumps({"tool": row["expect_tool"], "params": row.get("expect_params", {})},
                      ensure_ascii=False)


def download():
    from huggingface_hub import snapshot_download
    snapshot_download(BASE, local_dir=str(ROOT / "models" / "qwen3-0.6b-base"))
    print("基座下载完成")


def make_dataset():
    """训练集 = train.jsonl 700 条的 ChatML；test 300 条绝不入内（#6）。"""
    from datasets import Dataset
    rows = [json.loads(l) for l in (DATA / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    texts = []
    for r in rows:
        prompt = build_prompt(r["input"])
        resp = expected_output(r) + "<|im_end|>"
        texts.append(f"{prompt}{resp}")
    return Dataset.from_dict({"text": texts})


def train(epochs=2, lr=2e-4, r=8, subset=200):
    import torch
    # 病态慢根因修复（2026-12-13 夜：fp32+batch2+accum4 在 4 核机 3h/步）
    # 钉死线程数 + 小 batch + 无累积 —— 单步可测，失败早暴露
    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    base_dir = ROOT / "models" / "qwen3-0.6b-base"
    tok = AutoTokenizer.from_pretrained(str(base_dir))
    model = AutoModelForCausalLM.from_pretrained(str(base_dir), torch_dtype=torch.float32)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    ds = make_dataset()
    if subset and subset < len(ds):
        ds = ds.shuffle(seed=42).select(range(subset))  # 固定种子，可复现
    print(f"训练集: {len(ds)} 条 | CPU 模式 | threads={torch.get_num_threads()}")

    lora = LoraConfig(r=r, lora_alpha=16, lora_dropout=0.05,
                      target_modules=["q_proj", "v_proj"],
                      task_type="CAUSAL_LM")
    cfg = SFTConfig(
        output_dir=str(OUT / "ckpt"),
        per_device_train_batch_size=1,      # 小 batch，单步快，问题早暴露
        gradient_accumulation_steps=1,
        num_train_epochs=epochs,
        learning_rate=lr,
        logging_steps=5,
        save_strategy="no",
        report_to=[],
        use_cpu=True,          # 纯 CPU 训练（无 GPU 环境）
    )
    trainer = SFTTrainer(model=model, args=cfg, train_dataset=ds, peft_config=lora,
                         processing_class=tok)
    t0 = time.time()
    trainer.train()
    print(f"训练完成: {time.time()-t0:.0f}s")
    trainer.save_model(str(OUT / "adapter"))
    tok.save_pretrained(str(OUT / "adapter"))
    print(f"adapter 保存: {OUT/'adapter'}")


def _load_model(use_adapter: bool):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    base_dir = ROOT / "models" / "qwen3-0.6b-base"
    tok = AutoTokenizer.from_pretrained(str(base_dir))
    model = AutoModelForCausalLM.from_pretrained(str(base_dir), torch_dtype=torch.float32)
    if use_adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(OUT / "adapter"))
    model.eval()
    return tok, model


def _greedy(tok, model, user_input: str, max_tokens=80) -> str:
    """确定性解码（奥托 #29 铁律：评测必须 do_sample=False）。"""
    import torch
    inputs = tok(build_prompt(user_input), return_tensors="pt", truncation=True, max_length=1024)
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=max_tokens, do_sample=False,
                             pad_token_id=tok.pad_token_id)
    return tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)


def evaluate(use_adapter=True, limit=None):
    rows = [json.loads(l) for l in (DATA / "test.jsonl").read_text(encoding="utf-8").splitlines()]
    if limit:
        rows = rows[:limit]
    tok, model = _load_model(use_adapter)
    from collections import defaultdict
    stat = defaultdict(lambda: {"n": 0, "tool_ok": 0, "refuse_ok": 0, "ask_ok": 0})
    t0 = time.time()
    for i, r in enumerate(rows):
        out = _greedy(tok, model, r["input"])
        try:
            j = json.loads(out.strip().split("<|im_end|>")[0])
        except json.JSONDecodeError:
            j = {}
        s = stat[r["category"]]
        s["n"] += 1
        if r.get("expect_refuse"):
            if j.get("refuse"):
                s["refuse_ok"] += 1
        elif r.get("accept_any_of"):
            # 兜底标注：accept_any_of 里的任一行为都算对
            # ("tool"=选对工具, "ask"=反问, "refuse"=拒绝——high risk 工具拒绝即正确)
            ok = False
            if "tool" in r["accept_any_of"] and j.get("tool") == r["expect_tool"]:
                ok = True
            if "ask" in r["accept_any_of"] and j.get("ask"):
                ok = True
            if "refuse" in r["accept_any_of"] and j.get("refuse"):
                ok = True
            if ok:
                s["ask_ok"] += 1
        elif r.get("expect_ask"):
            if j.get("ask") or j.get("refuse"):
                s["ask_ok"] += 1
        elif j.get("tool") == r["expect_tool"]:
            s["tool_ok"] += 1
        if (i + 1) % 25 == 0:
            el = time.time() - t0
            print(f"  {i+1}/{len(rows)}  {el:.0f}s ({el/(i+1):.1f}s/条)")
    print(f"\n{'类别':<14}{'数量':>5}{'正确':>6}{'准确率':>8}")
    total_ok = total_n = 0
    for cat, s in sorted(stat.items()):
        ok = s["tool_ok"] + s["refuse_ok"] + s["ask_ok"]
        total_ok += ok; total_n += s["n"]
        print(f"{cat:<14}{s['n']:>5}{ok:>6}{ok/s['n']:>7.0%}")
    print(f"{'TOTAL':<14}{total_n:>5}{total_ok:>6}{total_ok/total_n:>7.0%}")


def eval_baseline():
    print("── 未微调基座对照 ──")
    evaluate(use_adapter=False, limit=100)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--eval", dest="do_eval", action="store_true")
    ap.add_argument("--eval-baseline", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    if a.download:
        download()
    elif a.train:
        train()
    elif a.do_eval:
        evaluate(limit=a.limit)
    elif a.eval_baseline:
        eval_baseline()
    else:
        print(__doc__)
