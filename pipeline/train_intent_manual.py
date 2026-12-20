#!/usr/bin/env python3
"""手写极简 LoRA 训练循环 —— 绕开 trl SFTTrainer（其 CPU 数据管线病态：3h/步）。
实测：手写 fwd+bwd 295 tokens = 8s/次，torch 无问题。

用法: python train_intent_manual.py [--subset 200] [--epochs 2]
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
OUT = ROOT / "models" / "intent-lora"

import torch
torch.set_num_threads(3)
torch.set_num_interop_threads(1)


def main(subset=200, epochs=2, lr=2e-4, r=8):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model

    base_dir = ROOT / "models" / "qwen3-0.6b-base"
    tok = AutoTokenizer.from_pretrained(str(base_dir))
    model = AutoModelForCausalLM.from_pretrained(str(base_dir), dtype=torch.float32)
    tok.pad_token = tok.eos_token

    lora = LoraConfig(r=r, lora_alpha=16, lora_dropout=0.05,
                      target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM")
    model = get_peft_model(model, lora)
    model.train()
    model.print_trainable_parameters()

    rows = [json.loads(l) for l in (ROOT / "tests" / "intent" / "train.jsonl")
            .read_text(encoding="utf-8").splitlines()]
    import random
    random.Random(42).shuffle(rows)
    rows = rows[:subset]
    print(f"训练: {len(rows)} 条 × {epochs} epochs = {len(rows)*epochs} 步")

    from train_intent import build_prompt, expected_output
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr)
    t0 = time.time()
    step = 0
    for ep in range(epochs):
        for i, row in enumerate(rows):
            # 只对 assistant 段算 loss：labels 把 prompt 部分置 -100
            prompt = build_prompt(row["input"])
            answer = expected_output(row) + tok.eos_token
            p_ids = tok(prompt, return_tensors="pt").input_ids
            a_ids = tok(answer, return_tensors="pt").input_ids
            input_ids = torch.cat([p_ids, a_ids], dim=1)
            labels = input_ids.clone()
            labels[:, :p_ids.shape[1]] = -100  # prompt 段不参与 loss

            out = model(input_ids=input_ids, labels=labels)
            out.loss.backward()
            optimizer.step()
            optimizer.zero_grad()
            step += 1
            if step % 10 == 0:
                el = time.time() - t0
                print(f"step {step}/{len(rows)*epochs} loss={out.loss.item():.3f} "
                      f"{el:.0f}s ({el/step:.1f}s/步)", flush=True)
    print(f"训练完成: {time.time()-t0:.0f}s 总步数 {step}")
    model.save_pretrained(str(OUT / "adapter"))
    tok.save_pretrained(str(OUT / "adapter"))
    print(f"adapter: {OUT/'adapter'}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", type=int, default=200)
    ap.add_argument("--epochs", type=int, default=2)
    a = ap.parse_args()
    main(subset=a.subset, epochs=a.epochs)
