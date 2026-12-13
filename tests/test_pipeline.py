"""End-to-end run() with a mocked clock, a file data source and a fake sender."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from etf_alert.main import main, run

TPE = ZoneInfo("Asia/Taipei")
FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
SETTINGS = str(ROOT / "config" / "settings.yaml")
ALLDAY = str(FIX / "settings.allday.yaml")
WATCH = str(ROOT / "config" / "watchlist.yaml")


def _payload(tmp_path, rows, day="20261211", hhmmss="10:00:00"):
    msg = [{"a": c, "b": c, "e": e, "f": f, "g": g, "i": day, "j": hhmmss} for c, e, f, g in rows]
    p = tmp_path / "payload.json"
    p.write_text(json.dumps({"msgArray": msg}), encoding="utf-8")
    return str(p)


class FakeSender:
    def __init__(self):
        self.calls = []

    def __call__(self, url, message):
        self.calls.append(message)
        return True


def _run(tmp_path, now, source, sender, settings=SETTINGS, dry_run=False):
    return run(dry_run=dry_run, settings_path=settings, watchlist_path=WATCH, now=now,
               source_file=source, state_dir=str(tmp_path / "state"), sender=sender,
               webhook="https://example.invalid/hook")


def test_weekend_is_skipped_without_fetching(tmp_path):
    sender = FakeSender()
    sat = datetime(2026, 12, 12, 10, 0, tzinfo=TPE)
    res = _run(tmp_path, sat, str(tmp_path / "missing.json"), sender)
    assert res["skipped_reason"] == "outside_window"
    assert sender.calls == []


def test_alert_sent_once_then_deduplicated_across_runs(tmp_path):
    # 3.0% premium; second run (5 min later, same rate) must not resend.
    src = _payload(tmp_path, [("0050", "103.00", "100.00", "3.00"), ("0056", "100", "100", "0")])
    sender = FakeSender()
    first = _run(tmp_path, datetime(2026, 12, 11, 10, 1, tzinfo=TPE), src, sender)
    assert first["sent"] == 1 and len(sender.calls) == 1
    src2 = _payload(tmp_path, [("0050", "103.00", "100.00", "3.00")], hhmmss="10:05:00")
    second = _run(tmp_path, datetime(2026, 12, 11, 10, 6, tzinfo=TPE), src2, sender)
    assert second["sent"] == 0 and len(sender.calls) == 1
    state = json.loads((tmp_path / "state" / "alert_state.json").read_text(encoding="utf-8"))
    assert state["alerts"]["0050"]["premium"]["count"] == 1


def test_dry_run_sends_nothing_and_writes_no_state(tmp_path):
    src = _payload(tmp_path, [("0050", "103.00", "100.00", "3.00")])
    sender = FakeSender()
    res = _run(tmp_path, datetime(2026, 12, 11, 10, 1, tzinfo=TPE), src, sender, dry_run=True)
    assert res["matched"] == 1 and res["sent"] == 0 and sender.calls == []
    assert not (tmp_path / "state" / "alert_state.json").exists()


def test_heartbeat_not_sent_at_open(tmp_path):
    # "盤中監控結束" must not be posted at 08:51 just because the first run found nothing.
    src = _payload(tmp_path, [("0056", "100", "100", "0")], hhmmss="08:50:30")
    sender = FakeSender()
    _run(tmp_path, datetime(2026, 12, 11, 8, 51, tzinfo=TPE), src, sender)
    assert sender.calls == []


def test_heartbeat_sent_once_near_close_when_no_alerts_today(tmp_path):
    src = _payload(tmp_path, [("0056", "100", "100", "0")], hhmmss="13:29:00")
    sender = FakeSender()
    now = datetime(2026, 12, 11, 13, 30, tzinfo=TPE)
    _run(tmp_path, now, src, sender)
    _run(tmp_path, now.replace(minute=35), src, sender)
    assert len(sender.calls) == 1
    assert "每日狀態報告" in sender.calls[0]["embeds"][0]["title"]


def test_no_heartbeat_if_an_alert_was_sent_earlier_today(tmp_path):
    sender = FakeSender()
    hot = _payload(tmp_path, [("0050", "103.00", "100.00", "3.00")])
    _run(tmp_path, datetime(2026, 12, 11, 10, 1, tzinfo=TPE), hot, sender)
    calm = _payload(tmp_path, [("0050", "100", "100", "0")], hhmmss="13:29:00")
    _run(tmp_path, datetime(2026, 12, 11, 13, 30, tzinfo=TPE), calm, sender)
    assert len(sender.calls) == 1  # only the alert, no "今日無訊號" heartbeat


def test_cli_mock_clock_on_live_fixture(tmp_path, monkeypatch, caplog):
    # Real TWSE snapshot of Fri 2026-12-11 (post-close, ~17:00) + clock mocked to 17:10.
    monkeypatch.setattr("sys.argv", [
        "etf_alert", "--dry-run", "--config", ALLDAY,
        "--now", "2026-12-11T17:10:00+08:00",
        "--source-file", str(FIX / "twse_live_20261211.json"),
        "--state-dir", str(tmp_path / "state"),
    ])
    caplog.set_level("INFO")
    assert main() == 0
    assert "total=366" in caplog.text


def test_cli_summary_md_for_github_step_summary(tmp_path, monkeypatch):
    out = tmp_path / "summary.md"
    monkeypatch.setattr("sys.argv", [
        "etf_alert", "--dry-run", "--config", ALLDAY,
        "--now", "2026-12-11T17:10:00+08:00",
        "--source-file", str(FIX / "twse_live_20261211.json"),
        "--state-dir", str(tmp_path / "state"), "--summary-md", str(out),
    ])
    assert main() == 0
    text = out.read_text(encoding="utf-8")
    assert "| 366 | 192 | 4 | 0 |" in text      # total valid matched sent
    assert "00715L" in text and "dry-run" in text


def test_cli_summary_md_when_outside_window(tmp_path, monkeypatch):
    out = tmp_path / "summary.md"
    monkeypatch.setattr("sys.argv", [
        "etf_alert", "--now", "2026-12-12T10:00:00+08:00",
        "--state-dir", str(tmp_path / "state"), "--summary-md", str(out),
    ])
    assert main() == 0
    assert "時段外" in out.read_text(encoding="utf-8")
