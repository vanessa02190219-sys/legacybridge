"""文件类型识别层——不依赖 LLM 的第一道分类。"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

# 类型 -> (扩展名集合, 执行方式模板)
TYPES = {
    "python":     ([".py"],  'python "{entry}" {args}'),
    "shell":      ([".sh"],  'bash "{entry}" {args}'),
    "batch":      ([".bat", ".cmd"], 'cmd /c "{entry}" {args}'),
    "powershell": ([".ps1"], 'powershell -ExecutionPolicy Bypass -File "{entry}" {args}'),
    "vbs":        ([".vbs"], 'cscript //nologo "{entry}" {args}'),
    "javascript": ([".js"],  'node "{entry}" {args}'),
    "excel_macro": ([".xlsm"], None),   # 特殊：需 openpyxl/xlwings 解析，Phase 0 先标记不执行
    "binary":     ([".exe", ".dll"], None),  # REA 领域，Phase 0 只标记
}


@dataclass
class ScriptInfo:
    path: Path
    stype: str            # TYPES 的 key，未知为 "unknown"
    entry: str            # 相对客户脚本根的路径
    run_template: str | None


def detect(path: Path) -> ScriptInfo:
    ext = path.suffix.lower()
    for stype, (exts, tmpl) in TYPES.items():
        if ext in exts:
            return ScriptInfo(path=path, stype=stype,
                              entry=path.name, run_template=tmpl)
    return ScriptInfo(path=path, stype="unknown", entry=path.name, run_template=None)
