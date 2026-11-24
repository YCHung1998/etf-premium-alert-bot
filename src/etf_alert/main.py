import argparse
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import load_settings, load_watchlist, webhook_url
from .twse_client import fetch_all_etfs
from .parser import parse_records, validate_record
from .event_engine import detect_direction, should_alert
from .state_manager import load_state, get_direction_state, mark_notified, save_state
from .notifier import build_message, send_discord
from .market_hours import in_monitor_window, taipei_now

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
    sent = 0
    skipped = 0

    for record in records:
        valid, reason = validate_record(
            record, now, settings.max_data_age_minutes, settings.consistency_tolerance
        )
        if not valid:
            skipped += 1
            logging.debug("%s skipped: %s", record["code"], reason)
            continue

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
