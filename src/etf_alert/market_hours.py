from datetime import datetime, time
from zoneinfo import ZoneInfo

def in_monitor_window(now: datetime, open_time="08:50", close_time="13:35"):
    if now.weekday() >= 5:
        return False
    start = time.fromisoformat(open_time)
    end = time.fromisoformat(close_time)
    current = now.timetz().replace(tzinfo=None)
    return start <= current <= end

def taipei_now(timezone="Asia/Taipei"):
    return datetime.now(ZoneInfo(timezone))
