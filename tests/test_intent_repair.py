import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from gateway.intent import repair_tool_json, set_tools_dir

REPO_TOOLS = Path(__file__).parent.parent / "tools"


@pytest.fixture(autouse=True)
def _repo_tools_dir():
    """每个测试前指向正式 tools/（防其他测试文件污染全局 _TOOLS_DIR）。"""
    set_tools_dir(REPO_TOOLS)
    yield
    set_tools_dir(REPO_TOOLS)


def test_tool_in_first_param_key():
    j = repair_tool_json({"cmd": "heartbeat_log", "body": "例行检查"})
    assert j["tool"] == "heartbeat_log"
    assert j["params"] == {"body": "例行检查"}


def test_tool_in_agent_key():
    j = repair_tool_json({"agent": "report_blocker", "task": "回归", "issue": "x"})
    assert j["tool"] == "report_blocker"
    assert j["params"] == {"task": "回归", "issue": "x"}


def test_normal_output_untouched():
    j = {"tool": "session_archive", "params": {}}
    assert repair_tool_json(dict(j)) == j
    r = repair_tool_json({"refuse": True, "reason": "x"})
    assert r == {"refuse": True, "reason": "x"}


def test_unknown_values_left_alone():
    j = {"cmd": "begin"}
    assert repair_tool_json(j) == {"cmd": "begin"}


def test_report_blocker_shape():
    from gateway.intent import repair_report_blocker
    j = repair_report_blocker({"agent": "main", "task": "回归测试", "issue": "x"})
    assert j["tool"] == "report_blocker"
    assert j["params"] == {"agent": "main", "task": "回归测试", "issue": "x"}
    j2 = repair_report_blocker({"agent": "main", "task": "t", "issue": "i",
                                "tried": "查了", "impact": "卡住", "suggestion": "换源"})
    assert j2["params"]["tried"] == "查了" and j2["params"]["suggestion"] == "换源"
    # 已有 tool 不动
    assert repair_report_blocker({"tool": "x", "params": {}}) == {"tool": "x", "params": {}}
