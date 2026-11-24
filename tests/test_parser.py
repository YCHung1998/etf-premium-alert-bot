from datetime import datetime
from zoneinfo import ZoneInfo
from etf_alert.parser import parse_records, validate_record

def test_parse_and_validate():
    payload = {"msgArray": [{
        "a": "009828", "b": "ETF", "e": "8.05", "f": "7.60",
        "g": "5.92", "i": "20261124", "j": "10:00:00"
    }]}
    records = parse_records(payload)
    rec = records[0]
    now = datetime(2026, 11, 24, 10, 1, tzinfo=ZoneInfo("Asia/Taipei"))
    ok, reason = validate_record(rec, now, max_age_minutes=10, tolerance=0.05)
    assert ok, reason

def test_reject_stale_record():
    payload = {"msgArray": [{
        "a": "009828", "b": "ETF", "e": "8.05", "f": "7.60",
        "g": "5.92", "i": "20261124", "j": "09:00:00"
    }]}
    rec = parse_records(payload)[0]
    now = datetime(2026, 11, 24, 10, 0, tzinfo=ZoneInfo("Asia/Taipei"))
    assert validate_record(rec, now)[1] == "stale_data"
