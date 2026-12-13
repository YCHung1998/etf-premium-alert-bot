import argparse
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import load_settings, load_watchlist, webhook_url
from .twse_client import fetch_all_etfs, load_payload_file
from .parser import parse_records, validate_record
from .event_engine import detect_direction, should_alert
from .state_manager import load_state, get_direction_state, mark_notified, save_state
from .notifier import build_message, send_discord, build_heartbeat_message
from .market_hours import in_monitor_window, taipei_now

HEARTBEAT_FILE_NAME = "heartbeat_state.json"
# The "今日無訊號" report goes out on a run in the last N minutes before market_close.
HEARTBEAT_LEAD_MINUTES = 10


def load_heartbeat_state(path):
    path = Path(path)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"last_heartbeat_date": None}


def save_heartbeat_state(path, state):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def alerts_sent_today(state):
    return any(
        int(d.get("count", 0)) > 0
        for item in state.get("alerts", {}).values()
        for d in item.values()
        if isinstance(d, dict)
    )


def should_send_heartbeat(now, market_close, state, heartbeat_state):
    """Once per day, near close, only if no alert was sent at any point today."""
    if heartbeat_state.get("last_heartbeat_date") == now.date().isoformat():
        return False
    close = datetime.combine(now.date(), datetime.strptime(market_close, "%H:%M").time(), now.tzinfo)
    if now < close - timedelta(minutes=HEARTBEAT_LEAD_MINUTES):
        return False
    return not alerts_sent_today(state)


def resolve_paths(settings, state_dir):
    """alert/heartbeat state live in state_dir (default: folder of settings.state_file)."""
    base = Path(state_dir) if state_dir else Path(settings.state_file).parent
    return base / Path(settings.state_file).name, base / HEARTBEAT_FILE_NAME


def parse_now(text, timezone):
    tz = ZoneInfo(timezone)
    value = datetime.fromisoformat(text)
    return value.replace(tzinfo=tz) if value.tzinfo is None else value.astimezone(tz)


def run(dry_run=False, settings_path="config/settings.yaml", watchlist_path="config/watchlist.yaml",
        now=None, source_file=None, state_dir=None, sender=send_discord, webhook=None):
    """One monitoring pass. Returns a summary dict (also logged).

    now / source_file let tests and manual checks mock the clock and the TWSE snapshot.
    """
    settings = load_settings(settings_path)
    mode, symbols = load_watchlist(watchlist_path)
    dry_run = dry_run or settings.dry_run
    now = now or taipei_now(settings.timezone)
    state_path, heartbeat_path = resolve_paths(settings, state_dir)
    summary = {"now": now.isoformat(), "total": 0, "valid": 0, "matched": 0, "sent": 0,
               "heartbeat": False, "skipped_reason": None, "alerts": []}
    logging.info("Monitor start at %s (dry_run=%s)", now.isoformat(), dry_run)

    if not in_monitor_window(now, settings.market_open, settings.market_close):
        logging.info("Outside monitor window; skip.")
        summary["skipped_reason"] = "outside_window"
        return summary

    webhook = webhook if webhook is not None else webhook_url()
    if not dry_run and not webhook:
        raise RuntimeError("缺少 DISCORD_WEBHOOK_URL（非 dry-run 必須提供）")

    if source_file:
        payload = load_payload_file(source_file)
    else:
        payload = fetch_all_etfs(settings.source_url, settings.referer, settings.request_timeout_seconds)
    records = parse_records(payload, settings.timezone)
    if mode == "custom":
        records = [r for r in records if r["code"] in symbols]
    summary["total"] = len(records)

    state = load_state(state_path, now.date())
    heartbeat_state = load_heartbeat_state(heartbeat_path)

    for record in records:
        valid, reason = validate_record(
            record, now, settings.max_data_age_minutes, settings.consistency_tolerance
        )
        if not valid:
            logging.debug("%s skipped: %s", record["code"], reason)
            continue
        summary["valid"] += 1
        rate = record["premium_rate"]
        direction = detect_direction(rate, settings.premium_threshold, settings.discount_threshold)
        if not direction:
            continue

        direction_state = get_direction_state(state, record["code"], direction)
        ok, threshold = should_alert(
            rate, direction, direction_state,
            settings.premium_threshold, settings.discount_threshold, settings.realert_step
        )
        if not ok:
            continue
        summary["matched"] += 1
        summary["alerts"].append({"code": record["code"], "name": record["name"],
                                  "direction": direction, "rate": rate, "threshold": threshold})

        message = build_message(record, direction, threshold, is_test=dry_run)
        if dry_run:
            logging.info("[DRY RUN] %s %s %+.2f%%", record["code"], direction, rate)
            continue

        sender(webhook, message)
        mark_notified(state, record["code"], direction, rate, now)
        save_state(state_path, state)  # persist right after each send
        summary["sent"] += 1
        logging.info("Alert sent: %s %s %.2f%%", record["code"], direction, rate)

    if not dry_run:
        save_state(state_path, state)

    if summary["valid"] and should_send_heartbeat(now, settings.market_close, state, heartbeat_state):
        if dry_run:
            logging.info("[DRY RUN] Daily heartbeat would be sent")
        else:
            sender(webhook, build_heartbeat_message(
                date=now.strftime("%Y-%m-%d"),
                market_open=settings.market_open,
                market_close=settings.market_close,
                total_checked=summary["total"],
                valid_count=summary["valid"],
                threshold_pct=settings.premium_threshold,
            ))
            heartbeat_state["last_heartbeat_date"] = now.date().isoformat()
            save_heartbeat_state(heartbeat_path, heartbeat_state)
            summary["heartbeat"] = True
            logging.info("Daily heartbeat sent")

    logging.info("Finished: total=%d valid=%d matched=%d sent=%d heartbeat=%s",
                 summary["total"], summary["valid"], summary["matched"], summary["sent"],
                 summary["heartbeat"])
    return summary


def summary_markdown(summary, dry_run):
    """Markdown block for $GITHUB_STEP_SUMMARY (one per run)."""
    mode = "dry-run" if dry_run else "正式"
    lines = [f"### ETF 監控 {summary['now'][:16].replace('T', ' ')}（{mode}）", ""]
    if summary["skipped_reason"] == "outside_window":
        return "\n".join(lines + ["時段外（週一至週五 08:50–13:35 台北），本輪跳過。", ""])
    lines += ["| 掃描 | 有效 | 符合 | 發送 | 日報 |", "|---|---|---|---|---|",
              f"| {summary['total']} | {summary['valid']} | {summary['matched']} | {summary['sent']} "
              f"| {'✅' if summary['heartbeat'] else '—'} |", ""]
    if summary["alerts"]:
        lines += ["| 代碼 | 名稱 | 折溢價 | 門檻 |", "|---|---|---|---|"]
        lines += [f"| {a['code']} | {a['name'][:20]} | {a['rate']:+.2f}% | {a['threshold']:+.2f}% |"
                  for a in summary["alerts"]]
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="TWSE ETF premium/discount alert bot")
    parser.add_argument("--dry-run", action="store_true", help="不送 Discord、不寫狀態，只列出符合事件")
    parser.add_argument("--config", default="config/settings.yaml", help="設定檔路徑")
    parser.add_argument("--watchlist", default="config/watchlist.yaml", help="監控清單路徑")
    parser.add_argument("--state-dir", default=None,
                        help="狀態檔資料夾（alert_state.json / heartbeat_state.json），預設 data/")
    parser.add_argument("--now", default=None,
                        help="模擬時間（ISO 8601，例 2026-12-11T10:00:00+08:00），測試用")
    parser.add_argument("--source-file", default=None,
                        help="改讀本地 all_etf.txt 快照而不連 TWSE，測試用")
    parser.add_argument("--summary-md", default=None,
                        help="把本輪結果以 Markdown 附加到此檔（GitHub Actions: $GITHUB_STEP_SUMMARY）")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )
    try:
        now = parse_now(args.now, load_settings(args.config).timezone) if args.now else None
        settings_dry = load_settings(args.config).dry_run
        summary = run(dry_run=args.dry_run, settings_path=args.config, watchlist_path=args.watchlist,
                      now=now, source_file=args.source_file, state_dir=args.state_dir)
        if args.summary_md:
            with open(args.summary_md, "a", encoding="utf-8") as f:
                f.write(summary_markdown(summary, args.dry_run or settings_dry) + "\n")
        return 0
    except Exception:
        logging.exception("Monitor failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
