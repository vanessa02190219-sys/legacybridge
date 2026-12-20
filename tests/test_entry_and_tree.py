"""评审遗留 #2/#3 回归：entry 路径穿越约束 + 进程树超时治理。"""
import sys
import time
from pathlib import Path

import yaml
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from executor import execute


@pytest.fixture()
def env(tmp_path):
    tools = tmp_path / "tools"; tools.mkdir()
    scripts = tmp_path / "scripts"; scripts.mkdir()
    (tools / "ok.yaml").write_text(yaml.dump(
        {"name": "ok", "type": "python", "entry": "ok.py", "params": {},
         "risk": "low", "approval": "auto", "timeout": 30},
        allow_unicode=True, sort_keys=False), encoding="utf-8")
    (scripts / "ok.py").write_text("print('ok')\n", encoding="utf-8")
    return tmp_path, tools, scripts


def _run(tools, scripts, name, entry=None, timeout=None, params=None):
    """直接改 YAML 注入恶意 entry 后执行。"""
    y = tools / f"{name}.yaml"
    data = yaml.safe_load(y.read_text(encoding="utf-8"))
    if entry is not None:
        data["entry"] = entry
    if timeout is not None:
        data["timeout"] = timeout
    y.write_text(yaml.dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return execute(tools, name, params or {}, confirmed=True, scripts_dir=scripts)


def test_entry_traversal_outside_boundary_blocked(env, tmp_path):
    """../../ 逃到信任边界外 → entry 拦截。"""
    tmp_path, tools, scripts = env
    # 逃到 tmp_path 的外面（tmp 的父目录），必然不在 base_dir 也不在仓库内
    outside = (tmp_path / "../../outside_marker.py").resolve()
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text("print('evil')\n", encoding="utf-8")
    rel = "../outside_marker.py"
    r = _run(tools, scripts, "ok", entry=rel)
    assert r.blocked == "entry" and "越界" in r.stdout_tail


def test_entry_absolute_path_blocked(env):
    tmp_path, tools, scripts = env
    r = _run(tools, scripts, "ok", entry=r"C:\Windows\System32\cmd.exe")
    assert r.blocked == "entry" and "绝对路径" in r.stdout_tail


def test_entry_within_base_ok(env):
    tmp_path, tools, scripts = env
    r = _run(tools, scripts, "ok")
    assert r.exit_code == 0 and r.blocked is None


def test_timeout_kills_process_tree(env):
    """子进程无视自身超时 → executor 树杀整棵。"""
    tmp_path, tools, scripts = env
    if sys.platform == "win32":
        (scripts / "ok.py").write_text(
            "import subprocess, sys\n"
            "subprocess.Popen(['ping', '-n', '60', '127.0.0.1'])\n"
            "print('parent alive')\n", encoding="utf-8")
    else:
        (scripts / "ok.py").write_text(
            "import subprocess, sys\n"
            "subprocess.Popen(['sleep', '60'])\n"
            "print('parent alive')\n", encoding="utf-8")
    t0 = time.time()
    r = _run(tools, scripts, "ok", timeout=3)
    dt = time.time() - t0
    assert r.exit_code == -9
    assert "含子进程树" in r.stdout_tail
    assert dt < 10  # 3s 超时 + 树杀，绝不等满 60s
