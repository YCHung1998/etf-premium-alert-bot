from datetime import datetime
from zoneinfo import ZoneInfo

def _float(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text in {"", "-", "--", "N/A", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None

def parse_records(payload, timezone="Asia/Taipei"):
    records = []
    for row in payload.get("msgArray", []):
        code = str(row.get("a", "")).strip()
        name = str(row.get("b", "")).strip()
        market_price = _float(row.get("e"))
        nav = _float(row.get("f"))
        official_rate = _float(row.get("g"))
        date_text = str(row.get("i", "")).strip()
        time_text = str(row.get("j", "")).strip()
        if not code:
            continue
        calculated_rate = None
        if market_price is not None and nav is not None and nav > 0:
            calculated_rate = (market_price / nav - 1.0) * 100.0
        timestamp = None
        try:
            timestamp = datetime.strptime(date_text + " " + time_text, "%Y%m%d %H:%M:%S").replace(
                tzinfo=ZoneInfo(timezone)
            )
        except ValueError:
            pass
        records.append({
            "code": code, "name": name, "market_price": market_price, "nav": nav,
            "premium_rate": official_rate, "calculated_rate": calculated_rate,
            "record_date": date_text, "record_time": time_text, "timestamp": timestamp,
        })
    return records

def validate_record(record, now, max_age_minutes=10, tolerance=0.05):
    from datetime import timedelta
    if record["market_price"] is None or record["market_price"] <= 0:
        return False, "missing_or_invalid_market_price"
    if record["nav"] is None or record["nav"] <= 0:
        return False, "missing_or_invalid_nav"
    if record["premium_rate"] is None:
        return False, "missing_or_invalid_premium_rate"
    ts = record["timestamp"]
    if ts is None:
        return False, "invalid_timestamp"
    if ts.date() != now.date():
        return False, "not_today"
    age = (now - ts).total_seconds()
    if age < -60:
        return False, "timestamp_in_future"
    if age > max_age_minutes * 60:
        return False, "stale_data"
    calc = record["calculated_rate"]
    if calc is None or abs(calc - record["premium_rate"]) > tolerance:
        return False, "premium_consistency_mismatch"
    return True, "ok"
