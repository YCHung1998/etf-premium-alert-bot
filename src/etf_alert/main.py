import argparse
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import load_settings, load_watchlist, webhook_url
from .twse_client import fetch_all_etfs
from .parser import parse_records, validate_record
from .event_engine import detect_direction, should_alert
from .state_manager import load_state, get_direction_state, mark_notified, save_state
from .notifier import build_message, send_discord, build_heartbeat_message
from .market_hours import in_monitor_window, taipei_now


HEARTBEAT_STATE_FILE = "data/heartbeat_state.json"


def load_heartbeat_state():
    """Load heartbeat state to track if daily heartbeat was sent"""
    import json
    from pathlib import Path
    path = Path(HEARTBEAT_STATE_FILE)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"last_heartbeat_date": None}


def save_heartbeat_state(state):
    """Save heartbeat state"""
    import json
    from pathlib import Path
    path = Path(HEARTBEAT_STATE_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def should_send_heartbeat(now, heartbeat_state):
    """Check if we should send daily heartbeat (once per day after market open)"""
    today = now.date().isoformat()
    last_date = heartbeat_state.get("last_heartbeat_date")
    
    # Send if not sent today yet, and it's during market hours
    return last_date != today


def run(dry_run=False, settings_path="config/settings.yaml", watchlist_path="config/watchlist.yaml"):
    settings = load_settings(settings_path)
    mode, symbols = load_watchlist(watchlist_path)
    now = taipei_now(settings.timezone)
    logging.info("Monitor start at %s", now.isoformat())

    if not in_monitor_window(now, settings.market_open, settings.market_close):
        logging.info("Outside monitor window; skip.")
        return 0

    payload = fetch_all_etfs(settings.source_url, settings.referer, settings.request_timeout_seconds)
    records = parse_records(payload, settings.timezone)
    if mode == "custom":
        records = [r for r in records if r["code"] in symbols]

    state = load_state(settings.state_file, now.date())
    heartbeat_state = load_heartbeat_state()
    sent = 0
    skipped = 0
    has_valid_data = False

    for record in records:
        valid, reason = validate_record(
            record, now, settings.max_data_age_minutes, settings.consistency_tolerance
        )
        if not valid:
            skipped += 1
            logging.debug("%s skipped: %s", record["code"], reason)
            continue

        has_valid_data = True
        rate = record["premium_rate"]
        direction = detect_direction(rate, settings.premium_threshold, settings.discount_threshold)
        if not direction:
            continue

        direction_state = get_direction_state(state, record["code"], direction)
        should_send, threshold = should_alert(
            rate, direction, direction_state,
            settings.premium_threshold, settings.discount_threshold, settings.realert_step
        )
        if not should_send:
            continue

        message = build_message(record, direction, threshold, is_test=dry_run or settings.dry_run)
        if dry_run or settings.dry_run:
            logging.info("[DRY RUN] %s", message["embeds"][0]["title"])
            continue

        send_discord(webhook_url(), message)
        mark_notified(state, record["code"], direction, rate, now)
        save_state(settings.state_file, state)
        sent += 1
        logging.info("Alert sent: %s %s %.2f%%", record["code"], direction, rate)

    save_state(settings.state_file, state)
    logging.info("Finished: total=%d sent=%d invalid=%d", len(records), sent, skipped)

    # Send daily heartbeat if no alerts sent and we have valid data
    if sent == 0 and has_valid_data and should_send_heartbeat(now, heartbeat_state):
        if not dry_run and not settings.dry_run:
            heartbeat_msg = build_heartbeat_message(
                date=now.strftime("%Y-%m-%d"),
                market_open=settings.market_open,
                market_close=settings.market_close,
                total_checked=len(records),
                valid_count=len(records) - skipped,
                threshold_pct=settings.premium_threshold
            )
            send_discord(webhook_url(), heartbeat_msg)
            heartbeat_state["last_heartbeat_date"] = now.date().isoformat()
            save_heartbeat_state(heartbeat_state)
            logging.info("Daily heartbeat sent")
        else:
            logging.info("[DRY RUN] Daily heartbeat would be sent")

    return 0


def main():
    parser = argparse.ArgumentParser(description="TWSE ETF premium/discount alert bot")
    parser.add_argument("--dry-run", action="store_true", help="不送 Discord，只列出符合事件")
    parser.add_argument("--config", default="config/settings.yaml", help="設定檔路徑 (預設: config/settings.yaml)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )
    try:
        return run(dry_run=args.dry_run, settings_path=args.config)
    except Exception:
        logging.exception("Monitor failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())