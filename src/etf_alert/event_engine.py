def detect_direction(rate, premium_threshold=5.0, discount_threshold=-5.0):
    if rate >= premium_threshold:
        return "premium"
    if rate <= discount_threshold:
        return "discount"
    return None

def should_alert(rate, direction, direction_state, premium_threshold=5.0,
                 discount_threshold=-5.0, realert_step=1.0):
    if direction == "premium":
        threshold = (direction_state.get("last_notified") + realert_step
                     if direction_state.get("last_notified") is not None
                     else premium_threshold)
        return rate >= threshold, threshold
    if direction == "discount":
        threshold = (direction_state.get("last_notified") - realert_step
                     if direction_state.get("last_notified") is not None
                     else discount_threshold)
        return rate <= threshold, threshold
    return False, None
