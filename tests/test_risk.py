import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))
from static_analyze import classify_risk


def test_digest_file_write_is_medium_not_high():
    assert classify_risk(["文件写/删", "文件写入"]) == "medium"


def test_mail_and_db_still_high():
    assert classify_risk(["发邮件"]) == "high"
    assert classify_risk(["数据库访问"]) == "high"
    assert classify_risk(["网络请求"]) == "high"


def test_no_side_effect_is_low():
    assert classify_risk([]) == "low"
