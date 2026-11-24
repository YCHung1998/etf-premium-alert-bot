import json
from pathlib import Path

def empty_state(day):
    return {"date": day.isoformat(), "alerts": {}}

def load_state(path, day):
    p = Path(path)
    if not p.exists():
        return empty_state(day)
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        state = empty_state(day)
    if state.get("date") != day.isoformat():
        return empty_state(day)
    if not isinstance(state.get("alerts"), dict):
        return empty_state(day)
    return state

def get_direction_state(state, code, direction):
    item = state.setdefault("alerts", {}).setdefault(code, {})
    return item.setdefault(direction, {"last_notified": None, "count": 0})

def mark_notified(state, code, direction, rate, event_time):
    item = get_direction_state(state, code, direction)
    item["last_notified"] = round(float(rate), 4)
    item["count"] = int(item.get("count", 0)) + 1
    item["last_notified_at"] = event_time.isoformat()

def save_state(path, state):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
