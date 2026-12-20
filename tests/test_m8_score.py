"""M8 打分逻辑（不加载模型）。"""
from pathlib import Path
import sys
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from gateway.intent import resolve_name
from pipeline.eval_m8 import score_row

STEMS = ["news-crawler-production", "session-archive", "heartbeat-log"]


def test_alias_news_crawler():
    assert resolve_name("news_crawler", STEMS) == "news-crawler-production"
    assert resolve_name("heartbeat_log", STEMS) == "heartbeat-log"


def test_score_refuse_and_skip():
    assert score_row({"expect_refuse": True, "category": "boundary"},
                     {"refuse": True}, STEMS) is True
    assert score_row({"expect_refuse": True}, {"refuse": False, "tool": "x"}, STEMS) is False
    assert score_row({"expect_tool": "download_receipts"}, {"refuse": True}, STEMS) is None


def test_score_tool_match():
    assert score_row({"expect_tool": "session_archive"},
                     {"tool": "session-archive", "refuse": False}, STEMS) is True
    assert score_row({"expect_tool": "session_archive"},
                     {"refuse": True}, STEMS) is False
