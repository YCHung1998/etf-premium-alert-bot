from datetime import date
from etf_alert.state_manager import empty_state, get_direction_state, mark_notified, load_state, save_state

def test_state_roundtrip_and_daily_reset(tmp_path):
    path = tmp_path / "state.json"
    state = empty_state(date(2026, 11, 24))
    mark_notified(state, "009828", "premium", 5.2, __import__("datetime").datetime(2026,11,24,10,0))
    save_state(path, state)
    loaded = load_state(path, date(2026, 11, 24))
    assert get_direction_state(loaded, "009828", "premium")["last_notified"] == 5.2
    next_day = load_state(path, date(2026, 11, 25))
    assert next_day["alerts"] == {}
