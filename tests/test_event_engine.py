from etf_alert.event_engine import detect_direction, should_alert

def test_first_premium_trigger():
    assert detect_direction(5.0) == "premium"
    ok, threshold = should_alert(5.0, "premium", {})
    assert ok and threshold == 5.0

def test_realert_is_relative_to_last_notification():
    state = {"last_notified": 5.2}
    assert should_alert(6.19, "premium", state)[0] is False
    assert should_alert(6.2, "premium", state)[0] is True
    state = {"last_notified": 6.8}
    assert should_alert(7.79, "premium", state)[0] is False
    assert should_alert(7.8, "premium", state)[0] is True

def test_discount_moves_more_negative():
    state = {"last_notified": -5.2}
    assert should_alert(-6.19, "discount", state)[0] is False
    assert should_alert(-6.2, "discount", state)[0] is True

def test_no_direction_inside_band():
    assert detect_direction(4.99) is None
    assert detect_direction(-4.99) is None
