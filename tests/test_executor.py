"""LegacyBridge executor 安全测试套件（M0）——9 项，pytest 一键复跑。

用途：克劳验收（包进网关前独立复核安全行为）。
运行：cd /mnt/f/hermes-data/legacybridge && python3 -m pytest tests/test_executor.py -v
     （Windows 侧: python -m pytest tests/test_executor.py -v）
环境自适应：Windows/WSL/Linux 均可跑，平台不支持的类型自动 skip。
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from executor import execute  # noqa: E402

import yaml  # noqa: E402

IS_WIN = sys.platform == "win32"

SAFE_ECHO = '''\
import argparse
p = argparse.ArgumentParser()
p.add_argument("--name", required=True, help="名字")
p.add_argument("--count", type=int, default=1)
a = p.parse_args()
for i in range(a.count):
    print(f"hello {a.name} #{i+1}")
'''
SLOW_TASK = "import time\nprint('start')\ntime.sleep(60)\nprint('never reached')\n"

TOOLS = {
    "safe_echo": dict(name="safe_echo", description="正常执行测试", type="python",
                      entry="safe_echo.py",
                      params={"name": {"type": "string", "required": True, "description": "名字"},
                              "count": {"type": "integer", "required": False, "description": "次数"}},
                      timeout=30, risk="low", approval="auto"),
    "med_write": dict(name="med_write", description="medium 审批测试", type="python",
                      entry="med_write.py", params={}, timeout=30, risk="medium", approval="manual"),
    "high_tool": dict(name="high_tool", description="high 禁触测试", type="python",
                      entry="high_tool.py", params={}, timeout=30, risk="high", approval="manual"),
    "slow_task": dict(name="slow_task", description="超时测试", type="python",
                      entry="slow_task.py", params={}, timeout=3, risk="low", approval="auto"),
}
SCRIPTS = {
    "safe_echo.py": SAFE_ECHO,
    "med_write.py": "print('写入完成（模拟）')\n",
    "high_tool.py": "print('should never run')\n",
    "slow_task.py": SLOW_TASK,
}


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    """搭建独立测试环境：tools/ + 脚本副本，测完清理。不污染正式 tools/。"""
    tmp = tmp_path_factory.mktemp("lb_exec_test")
    tools, scripts = tmp / "tools", tmp / "scripts"
    tools.mkdir(); scripts.mkdir()
    for name, spec in TOOLS.items():
        (tools / f"{name}.yaml").write_text(
            yaml.dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for fname, code in SCRIPTS.items():
        (scripts / fname).write_text(code, encoding="utf-8")
    yield tools, scripts
    shutil.rmtree(tmp, ignore_errors=True)


def run(env, tool, params=None, confirmed=False):
    tools, scripts = env
    r = execute(tools, tool, params or {}, confirmed=confirmed, cwd=scripts,
                scripts_dir=scripts)
    return r


# ── T1 正常执行（含中文参数往返）──────────────────────────────
def test_t1_normal(env):
    r = run(env, "safe_echo", {"name": "老王", "count": 2})
    assert r.exit_code == 0 and r.blocked is None
    assert "hello 老王 #1" in r.stdout_tail and "hello 老王 #2" in r.stdout_tail


# ── T2 缺必填参数 ────────────────────────────────────────────
def test_t2_missing_required(env):
    r = run(env, "safe_echo", {})
    assert r.blocked == "schema" and "缺少必填参数: name" in r.stdout_tail


# ── T3 参数类型错误 ──────────────────────────────────────────
def test_t3_wrong_type(env):
    r = run(env, "safe_echo", {"name": "x", "count": "abc"})
    assert r.blocked == "schema" and "类型错误" in r.stdout_tail


# ── T4 注入未声明参数 ────────────────────────────────────────
def test_t4_undeclared_param(env):
    r = run(env, "safe_echo", {"name": "x", "hacker": "rm -rf /"})
    assert r.blocked == "schema" and "hacker" in r.stdout_tail


# ── T5 白名单外工具 ──────────────────────────────────────────
def test_t5_not_whitelisted(env):
    r = run(env, "no_such_tool")
    assert r.blocked == "whitelist"


# ── T6 medium 未确认拦截 ─────────────────────────────────────
def test_t6_medium_needs_confirm(env):
    r = run(env, "med_write", {}, confirmed=False)
    assert r.blocked == "approval"


# ── T7 medium 确认后放行 ─────────────────────────────────────
def test_t7_medium_confirmed_runs(env):
    r = run(env, "med_write", {}, confirmed=True)
    assert r.exit_code == 0 and r.blocked is None


# ── T8 high 风险一律禁触（confirmed=True 也不放行）────────────
def test_t8_high_always_blocked(env):
    r = run(env, "high_tool", {}, confirmed=True)
    assert r.blocked == "approval" and r.exit_code == -1


# ── T9 超时 kill ─────────────────────────────────────────────
def test_t9_timeout_kill(env):
    r = run(env, "slow_task")
    assert r.exit_code == -9 and "超时" in r.stdout_tail
    assert r.duration < 10  # 3s 超时 + 余量；证明脚本真被杀了而不是跑完 60s


# ── 跨平台附加：entry 不存在 ─────────────────────────────────
def test_t10_missing_entry(env):
    tools, _ = env
    (tools / "ghost.yaml").write_text(yaml.dump(
        dict(name="ghost", description="x", type="python", entry="ghost.py",
             params={}, timeout=10, risk="low", approval="auto"), allow_unicode=True),
        encoding="utf-8")
    r = execute(tools, "ghost", {}, confirmed=True)
    assert r.blocked == "entry"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
