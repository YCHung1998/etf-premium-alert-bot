#!/usr/bin/env python3
"""Full-cycle demo with a mocked clock: fetch → detect → POST to webhook → save state → dedupe.

Uses the saved TWSE snapshot of Fri 2026-12-11, clock fixed at 17:10 Taipei, threshold ±1%
(tests/fixtures/settings.trigger.yaml) and a fake Discord webhook on 127.0.0.1 — the real
HTTP send path runs, nothing leaves the machine. Run 1 must post every match; run 2 (same
data) must post nothing. Writes a Markdown report (CI: $GITHUB_STEP_SUMMARY).

    uv run python scripts/e2e_demo.py [--summary report.md]
"""
import argparse
import json
import sys
import tempfile
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from etf_alert.main import run  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
NOW = datetime(2026, 12, 11, 17, 10, tzinfo=ZoneInfo("Asia/Taipei"))


def start_fake_webhook():
    posts = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, posts, f"http://127.0.0.1:{server.server_port}/webhook"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", help="append Markdown report to this file")
    args = ap.parse_args()

    server, posts, url = start_fake_webhook()
    rounds = []
    with tempfile.TemporaryDirectory() as state_dir:
        for label in ("第一輪", "第二輪（同資料，應去重）"):
            before = len(posts)
            res = run(settings_path=str(FIX / "settings.trigger.yaml"),
                      watchlist_path=str(ROOT / "config" / "watchlist.yaml"),
                      now=NOW, source_file=str(FIX / "twse_live_20261211.json"),
                      state_dir=state_dir, webhook=url)
            rounds.append((label, res, len(posts) - before))
        state = json.loads((Path(state_dir) / "alert_state.json").read_text(encoding="utf-8"))
    server.shutdown()

    (_, r1, p1), (_, r2, p2) = rounds
    checks = [
        ("第一輪有觸發", r1["sent"] > 0),
        ("webhook 收到的則數 = 第一輪發送數", p1 == r1["sent"]),
        ("第二輪不重複發送", r2["sent"] == 0 and p2 == 0),
        ("狀態檔記錄每檔各 1 次",
         sum(d.get("count", 0) for a in state["alerts"].values() for d in a.values()) == r1["sent"]),
    ]
    ok = all(passed for _, passed in checks)

    lines = [
        "## ETF 警示完整流程（模擬時間 2026-12-11 17:10 台北，門檻 ±1%）",
        "",
        "| 輪 | 說明 | 掃描 | 有效 | 發送 | webhook 收到 |",
        "|---|---|---|---|---|---|",
    ]
    for i, (label, res, posted) in enumerate(rounds, 1):
        lines.append(f"| {i} | {label} | {res['total']} | {res['valid']} | {res['sent']} | {posted} |")
    lines += ["", "| 檢查 | 結果 |", "|---|---|"]
    lines += [f"| {name} | {'✅' if passed else '❌'} |" for name, passed in checks]
    lines += ["", "<details><summary>第一輪發出的警示</summary>", "",
              "| 代碼 | 名稱 | 方向 | 折溢價 | 門檻 |", "|---|---|---|---|---|"]
    lines += [f"| {a['code']} | {a['name'][:20]} | {'溢價' if a['direction'] == 'premium' else '折價'} "
              f"| {a['rate']:+.2f}% | {a['threshold']:+.2f}% |" for a in r1["alerts"]]
    lines += ["", "</details>", ""]
    report = "\n".join(lines)
    print(report)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
