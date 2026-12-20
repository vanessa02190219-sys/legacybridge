"""评审遗留 #4：intent_8b 测试覆盖（不加载真 8B，mock HTTP）。"""
import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
_patch = patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gateway.intent_8b import make_8b_inferrer, _tool_catalog


def _write_tools(tmp_path):
    (tmp_path / "demo.yaml").write_text(
        "name: demo\ndescription: 演示工具\ntype: python\nentry: demo.py\n"
        "params:\n  code:\n    type: string\n    required: true\n    description: 标的代码\n"
        "  action:\n    type: string\n    required: false\n    description: 动作\n"
        "    enum: [buy, sell]\nrisk: low\napproval: auto\n", encoding="utf-8")
    return tmp_path


def test_catalog_includes_description_and_params(tmp_path):
    d = _write_tools(tmp_path)
    cat = _tool_catalog(d)
    assert "demo" in cat and "演示工具" in cat
    assert "code(string,必填)" in cat.replace(" ", "")
    assert "buy|sell" in cat


def _fake_8b_response(payload):
    """patch intent_8b 模块内的 urllib.request（它 import 的是整个模块）。"""
    resp = MagicMock()
    resp.read.return_value = json.dumps({
        "choices": [{"message": {"content": payload}}]
    }).encode("utf-8")
    opener = MagicMock()
    opener.open.return_value = resp
    opener_class = MagicMock(return_value=opener)
    return patch("gateway.intent_8b.urllib.request.build_opener", return_value=opener)


def test_infer_parses_tool_json(tmp_path):
    d = _write_tools(tmp_path)
    f = make_8b_inferrer()
    with _fake_8b_response('{"tool": "demo", "params": {"code": "002245"}}'):
        r = f("看下代码 002245", tools_dir=d)
    # 恢复全局 tools_dir，防泄漏影响其他测试（known_tools 是模块级状态）
    import gateway.intent as _im
    _im.set_tools_dir(ROOT / "tools")
    assert r["tool"] == "demo" and r["params"]["code"] == "002245"


def test_infer_repairs_tool_in_param_key(tmp_path):
    """8B 把工具名塞进顶层键（无 params 包裹）的已知跑偏形态 → 结构修复。"""
    d = _write_tools(tmp_path)
    f = make_8b_inferrer()
    with _fake_8b_response('{"cmd": "demo", "code": "600000"}'):
        r = f("查 600000", tools_dir=d)
    import gateway.intent as _im
    _im.set_tools_dir(ROOT / "tools")
    assert r["tool"] == "demo"


def test_infer_refuse_passthrough(tmp_path):
    d = _write_tools(tmp_path)
    f = make_8b_inferrer()
    with _fake_8b_response('{"refuse": true, "reason": "越界"}'):
        r = f("删库", tools_dir=d)
    assert r.get("refuse") is True


def test_infer_unparseable_output_refuses(tmp_path):
    d = _write_tools(tmp_path)
    f = make_8b_inferrer()
    with _fake_8b_response("我不会输出 JSON"):
        r = f("嗯嗯", tools_dir=d)
    assert r.get("refuse") is True and "无法解析" in r.get("reason", "")
