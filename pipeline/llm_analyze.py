"""LLM 语义分析层（可插拔）——基于静态报告，让模型补语义、定风险、出 YAML 草稿。
端点不可用时优雅降级：只返回静态层结果，管线不中断。"""
from __future__ import annotations
import json
import urllib.request
from dataclasses import dataclass

SYSTEM_PROMPT = """你是企业脚本封装助手。输入是一个脚本的静态分析报告(JSON)和源码片段。
你的任务：
1. 给出工具名和一句中文 description
   - 工具名必须是小写英文 snake_case（如 download_bank_receipts），禁止中文、空格、连字符
2. 解释每个候选参数的业务含义，推断 JSON Schema 类型
3. 给风险评级: low(只读/本地文件)/medium(写文件)/high(网络/邮件/数据库/删除)
4. 输出严格 JSON，schema 如下，不要输出任何其他文字:
{
 "name": "...", "description": "...",
 "params": [{"name","business_meaning","type","required","enum_suggestion":[]}],
 "risk": "low|medium|high",
 "notes": "分析中发现的注意事项，中文，可为空字符串"
}"""


@dataclass
class LLMResult:
    available: bool
    draft: dict | None      # 结构化草稿
    error: str | None = None


class LLMClient:
    def __init__(self, cfg: dict):
        self.base_url = cfg["base_url"].rstrip("/")
        self.model = cfg["model"]
        self.temperature = cfg.get("temperature", 0.1)
        self.timeout = cfg.get("timeout", 300)  # CPU 推理慢：长源码可能 2-4 分钟
        self.api_key = cfg.get("api_key", "none")

    def analyze(self, static_json: str, source_snippet: str) -> LLMResult:
        body = json.dumps({
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content":
                    f"静态分析报告:\n{static_json}\n\n源码片段(前4000字符):\n{source_snippet}"},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=body,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                content = json.loads(resp.read())["choices"][0]["message"]["content"]
            return LLMResult(available=True, draft=_extract_json(content))
        except Exception as e:
            return LLMResult(available=False, draft=None, error=str(e))


def _extract_json(text: str) -> dict | None:
    """容忍模型输出包裹 ```json 或前后杂文字。"""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1].lstrip("json").strip()
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None
