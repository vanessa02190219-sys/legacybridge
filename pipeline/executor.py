"""LegacyBridge 执行器——读 YAML 封装器，校验参数，分派 subprocess 原样执行。
铁律（对应方案 §3.3 安全四层）：
  1. 白名单：只跑 tools/ 下注册过的 YAML，禁止临时拼命令
  2. Schema 校验：参数类型/必填不合法直接拒绝，不碰脚本
  3. 风险分级：medium/high 必须 approval="confirmed" 才放行
  4. 全程日志：每次执行落 logs/executions.jsonl（谁、何时、什么参数、退出码、耗时）
执行方式：参数化 subprocess（列表传参，不经 shell 拼接），超时 SIGKILL。
"""
from __future__ import annotations
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

_IS_WIN = sys.platform == "win32"


def _runners() -> dict[str, list[str]]:
    """按平台返回各类型的解释器命令模板（Windows/WSL/Linux 自适应）。"""
    py = "python" if _IS_WIN else "python3"
    ps = ["powershell", "-ExecutionPolicy", "Bypass", "-File", "{entry}"] if _IS_WIN \
        else ["pwsh", "-File", "{entry}"]
    return {
        "python": [py, "{entry}"],
        "shell": ["bash", "{entry}"],
        "powershell": ps,
        "batch": ["cmd", "/c", "{entry}"] if _IS_WIN else None,
        "javascript": ["node", "{entry}"],
        "vbs": ["cscript", "//nologo", "{entry}"] if _IS_WIN else None,
    }


_TYPE_RUNNERS = _runners()

_TYPE_VALIDATORS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "path": lambda v: isinstance(v, str) and not v.startswith("~"),
}

# 传参形式：positional（裸值）/ named（--name value，适用于 argparse 风格脚本）
_PASS_STYLE = {
    "python": "named",      # argparse 脚本 --param value；sys.argv 脚本审查时改 positional
    "shell": "positional",
    "batch": "positional",
    "powershell": "named",
}


class ExecResult:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def __repr__(self):
        ok = "OK" if self.exit_code == 0 else f"FAIL({self.exit_code})"
        return f"[{ok}] {self.tool} {self.duration:.1f}s :: {self.stdout_tail}"


def load_tool(tools_dir: Path, name: str) -> dict:
    """白名单加载：只能加载 tools/ 下已注册的 YAML。"""
    p = tools_dir / f"{name}.yaml"
    if not p.exists():
        raise FileNotFoundError(f"工具未注册: {name}（白名单只认 tools/ 下的 YAML）")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def validate_params(tool: dict, params: dict) -> tuple[bool, str]:
    """Schema 校验：必填缺失 / 类型错误 / enum 越界 都拒绝。"""
    declared = tool.get("params") or {}
    for pname, spec in declared.items():
        if pname not in params or params[pname] in (None, ""):
            if spec.get("required"):
                return False, f"缺少必填参数: {pname}"
            continue
        v = params[pname]
        vtype = spec.get("type", "string")
        check = _TYPE_VALIDATORS.get(vtype)
        if check and not check(v):
            return False, f"参数 {pname} 类型错误: 期望 {vtype}, 得到 {type(v).__name__}"
        if spec.get("enum") and v not in spec["enum"]:
            return False, f"参数 {pname} 取值越界: {v!r} 不在 {spec['enum']}"
    unknown = set(params) - set(declared)
    if unknown:
        return False, f"未声明参数（白名单拒绝）: {sorted(unknown)}"
    return True, ""


def check_approval(tool: dict, confirmed: bool) -> tuple[bool, str]:
    risk = tool.get("risk", "medium")
    if risk == "high":
        return False, "high 风险工具禁止自动触发（方案安全铁律），需人工在脚本层操作"
    if risk == "medium" and not confirmed:
        return False, "medium 风险需要人工确认（confirmed=True）才能执行"
    return True, ""


def execute(tools_dir: Path, name: str, params: dict | None = None,
            confirmed: bool = False, cwd: Path | None = None,
            scripts_dir: Path | None = None, log_path: Path | None = None) -> ExecResult:
    params = params or {}
    t0 = time.time()
    base = {
        "tool": name, "ts": datetime.now().isoformat(timespec="seconds"),
        "params": params, "confirmed": confirmed,
    }
    try:
        tool = load_tool(tools_dir, name)
    except FileNotFoundError as e:
        return ExecResult(**base, exit_code=-1, duration=0, stdout_tail=str(e), blocked="whitelist")

    ok, why = validate_params(tool, params)
    if not ok:
        return ExecResult(**base, exit_code=-1, duration=0, stdout_tail=why, blocked="schema")

    ok, why = check_approval(tool, confirmed)
    if not ok:
        return ExecResult(**base, exit_code=-1, duration=0, stdout_tail=why, blocked="approval")

    stype = tool.get("type")
    tmpl = _TYPE_RUNNERS.get(stype)
    if not tmpl or not all(a for a in tmpl):
        # 该类型在本平台无解释器（如 Linux 无 cmd/cscript）
        return ExecResult(**base, exit_code=-1, duration=0,
                          stdout_tail=f"类型 {stype} 在本平台不可执行（{_TYPE_RUNNERS[stype]}）",
                          blocked="type")

    # 入口路径安全（评审问题9）：resolve 后必须落在信任边界内。
    # 信任边界 = base_dir 或 executor.py 所在仓库根（两者取其一命中即可）：
    # - 生产：tools_dir 在仓库内，边界=仓库（close-linked 的 ../ws-link 布局合法）
    # - 测试/嵌入式：tools_dir 在临时目录，边界=base_dir（其下脚本可达即可）
    # ROOT 外（绝对路径/../../ 逃到信任边界外）一律拒绝。
    repo_root = Path(__file__).resolve().parent.parent
    base_dir = Path(scripts_dir or tools_dir).resolve()
    raw_entry = Path(tool["entry"])
    if raw_entry.is_absolute():
        return ExecResult(**base, exit_code=-1, duration=0,
                          stdout_tail=f"entry 不允许绝对路径: {tool['entry']}", blocked="entry")
    entry_resolved = (base_dir / raw_entry).resolve()
    in_base = entry_resolved.is_relative_to(base_dir)
    in_repo = entry_resolved.is_relative_to(repo_root)
    if not (in_base or in_repo):
        return ExecResult(**base, exit_code=-1, duration=0,
                          stdout_tail=f"entry 越界（信任边界外拒绝）: {tool['entry']}", blocked="entry")
    entry = str(entry_resolved)
    if not entry_resolved.exists():
        # 本仓库内已知脚本库（受 ROOT 约束，不再吃 CWD 相对路径——评审问题9）
        for alt_name in ("real_corpus", "real_corpus2"):
            alt = (repo_root / alt_name / tool["entry"]).resolve()
            if alt.exists():
                entry = str(alt)
                break
        else:
            return ExecResult(**base, exit_code=-1, duration=0,
                              stdout_tail=f"入口脚本不存在: {tool['entry']}", blocked="entry")
    # Windows 反斜杠路径喂给 bash/pwsh 会被当转义符（\r → 回车等），
    # 127 报错串 'real_corpusheartbeat-log.sh' 就是这么来的。shell 类一律归一成正斜杠。
    if stype in ("shell", "javascript", "powershell"):
        entry = entry.replace("\\", "/")

    cmd = [a.replace("{entry}", entry) for a in tmpl]
    style = _PASS_STYLE.get(stype, "positional")
    for pname, spec in (tool.get("params") or {}).items():
        if pname not in params or params[pname] in (None, ""):
            continue
        v = params[pname]
        if v is True:
            cmd.append(f"--{pname}" if style == "named" else pname)
        elif v is False:
            continue
        elif style == "named":
            cmd += [f"--{pname}", str(v)]
        else:
            cmd.append(str(v))

    timeout = int(tool.get("timeout", 300))
    try:
        # 进程树超时治理（评审问题10）：不用 subprocess.run（只杀直接子进程），
        # 改 Popen + 平台级树杀：Windows taskkill /T，POSIX killpg。
        import os as _os
        import signal
        import subprocess
        kwargs = {}
        if _os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace",
                                cwd=str(cwd or Path.cwd()), **kwargs)
        try:
            out, err = proc.communicate(timeout=timeout)
            exit_code, tail = proc.returncode, (out + err)[-500:]
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            out, err = proc.communicate()
            exit_code, tail = -9, f"超时被 kill（>{timeout}s，含子进程树）"

        result = ExecResult(**base, exit_code=exit_code, duration=time.time() - t0,
                            stdout_tail=tail, blocked=None)
        _log(base, result, log_path)
        return result
    except Exception as e:
        result = ExecResult(**base, exit_code=-1, duration=time.time() - t0,
                            stdout_tail=f"executor 内部错误: {e}", blocked="error")
        _log(base, result, log_path)
        return result


def _kill_tree(proc: subprocess.Popen) -> None:
    """杀整个进程树（评审问题10）。

    Windows 陷阱：venv python.exe 是 shim，真 python 是它的子进程——shim 退出后
    proc.pid 已消失，taskkill 直接打 proc.pid 会 rc=128 找不到进程。
    对策：用 wmic 枚举 ParentProcessId 链，从叶子往上全杀 + proc.pid 兜底。
    POSIX：start_new_session → killpg 一刀切。
    """
    import os as _os
    if _os.name == "nt":
        # 先杀子孙（从父 PID 向下找一层；shim 场景真进程是 proc.pid 的子）
        pids = [str(proc.pid)]
        for _ in range(4):  # 最多 4 层深
            r = subprocess.run(
                ["wmic", "process", "where", f"ParentProcessId={pids[-1]}",
                 "get", "ProcessId"],
                capture_output=True, text=True)
            children = [ln.strip() for ln in (r.stdout or "").splitlines()
                        if ln.strip().isdigit()]
            if not children:
                break
            pids.extend(children)
        for pid in pids:
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
    else:
        import signal
        try:
            _os.killpg(proc.pid, signal.SIGKILL)  # start_new_session → pgid == pid
        except (ProcessLookupError, PermissionError):
            proc.kill()


def _log(base: dict, result: ExecResult, log_path: Path | None = None) -> None:
    log_path = log_path or (Path(__file__).parent.parent / "logs" / "executions.jsonl")
    log_path.parent.mkdir(exist_ok=True)
    rec = {**base, "exit_code": result.exit_code, "duration": round(result.duration, 2),
           "stdout_tail": result.stdout_tail[:500], "blocked": result.blocked}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    import sys
    root = Path(__file__).parent.parent
    name = sys.argv[1]
    args = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
    r = execute(root / "tools", name, args, confirmed=True)
    print(repr(r))
