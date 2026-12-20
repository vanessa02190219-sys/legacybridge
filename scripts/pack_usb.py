#!/usr/bin/env python3
"""打 U 盘演示包：拷运行所需源码+前端静态资源，不含大模型权重。

用法: python scripts/pack_usb.py [-o dist/usb-pack]
打开包内 start-demo.bat → 浏览器 http://127.0.0.1:8090/demo
"""
from __future__ import annotations
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIR = {".git", "__pycache__", "node_modules", ".pytest_cache", "models",
            ".venv", "venv", "dist"}
SKIP_FILE_SUF = {".pyc", ".sqlite", ".sqlite-journal"}
COPY_TOP = ("gateway", "pipeline", "tools", "docs", "tests", "real_corpus",
            "data", "ws-link", "real_corpus2", "ui-styles")
COPY_FILES = ("README.md", "STATE.md", "requirements.txt", "install.bat")


def _copy_tree(src: Path, dst: Path) -> None:
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return
    for p in src.rglob("*"):
        if any(part in SKIP_DIR for part in p.parts):
            continue
        if p.is_dir() or p.suffix in SKIP_FILE_SUF:
            continue
        rel = p.relative_to(src)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, out)


def pack(out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in COPY_TOP:
        src = ROOT / name
        if src.exists():
            _copy_tree(src, out / name)
    for name in COPY_FILES:
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, out / name)
    # 前端源不必进 U 盘（已构建进 gateway/static）
    (out / "logs").mkdir(exist_ok=True)
    (out / "start-demo.bat").write_text(
        "@echo off\r\n"
        "cd /d %~dp0\r\n"
        "set LB_REAL_INTENT=1\r\n"
        "echo 打开浏览器: http://127.0.0.1:8090/demo\r\n"
        "python -m uvicorn gateway.app:app --host 127.0.0.1 --port 8090\r\n",
        encoding="utf-8",
    )
    (out / "README-演示.txt").write_text(
        "遗珠 LegacyBridge — U 盘演示包\n"
        "\n"
        "1. 本机需已装 Python 3.11+（fastapi/uvicorn/pyyaml 等，见项目依赖）\n"
        "2. 意图模型（可选）：把 models/intent-lora 与 qwen3-0.6b-base 拷到包内 models/\n"
        "   不拷也能起服务，对话会走 stub（一律拒绝），审计/工具页仍可用\n"
        "3. 双击 start-demo.bat\n"
        "4. 浏览器打开 http://127.0.0.1:8090/demo  （预填一句口语，三步剧情）\n"
        "\n"
        "不包含：GGUF/8B 权重、node_modules、训练日志。\n",
        encoding="utf-8",
    )
    n = sum(1 for p in out.rglob("*") if p.is_file())
    print(f"打包完成：{out}  ({n} 个文件)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", default=str(ROOT / "dist" / "usb-pack"))
    pack(Path(ap.parse_args().o))
