#!/usr/bin/env python3
"""Run every reaction / no-reaction scenario through the real run() and preview the messages.

Each scenario fixes the clock (--now style) and the TWSE data, captures what the bot would
POST, and checks it against the expectation. Output: console table, optional HTML report
with rendered embeds, optional --send of test-tagged samples to the real webhook.

    uv run python scripts/scenarios.py --html report.html
    uv run python scripts/scenarios.py --send      # posts [測試用] samples (webhook: env or Keychain)
"""
import argparse
import copy
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from etf_alert.main import run  # noqa: E402
from etf_alert.notifier import send_discord  # noqa: E402

TPE = ZoneInfo("Asia/Taipei")
FIX = ROOT / "tests" / "fixtures"
PROD = str(ROOT / "config" / "settings.yaml")          # 08:50–13:35, ±2%
ALLDAY = str(FIX / "settings.allday.yaml")              # whole day, ±2%
WATCH = str(ROOT / "config" / "watchlist.yaml")
LIVE = str(FIX / "twse_live_20261211.json")
FAKE_HOOK = "https://fake.invalid/webhook"


def at(d, hh, mm):
    return datetime(2026, 12, d, hh, mm, tzinfo=TPE)


def payload(tmp, name, rows, hhmmss, day="20261211"):
    msg = [{"a": c, "b": n, "e": e, "f": f, "g": g, "i": day, "j": hhmmss} for c, n, e, f, g in rows]
    p = Path(tmp) / f"{name}.json"
    p.write_text(json.dumps({"msgArray": msg}, ensure_ascii=False), encoding="utf-8")
    return str(p)


CALM = [("0050", "元大台灣50", "100.00", "100.00", "0.00"),
        ("0056", "元大高股息", "40.00", "40.10", "-0.25")]
HOT = [("0050", "元大台灣50", "103.00", "100.00", "3.00")]
HOTTER = [("0050", "元大台灣50", "103.60", "100.00", "3.60")]


def scenarios(tmp):
    s1, s2, s3 = (str(Path(tmp) / x) for x in ("s1", "s2", "s3"))
    return [
        # (group, name, 說明, kwargs, expected messages, expect error)
        ("沒反應", "週末", "週六 10:00：時段外，連資料都不抓",
         dict(settings=PROD, now=at(12, 10, 0), src=payload(tmp, "calm", CALM, "10:00:00"), state=s1), 0, False),
        ("沒反應", "盤中無觸發", "平日 10:01：全部在 ±2% 內",
         dict(settings=PROD, now=at(11, 10, 1), src=payload(tmp, "calm1000", CALM, "10:00:00"), state=s1), 0, False),
        ("沒反應", "資料過期", "平日 10:40 收到 10:00 的資料（>10 分鐘）即使 +3% 也不發",
         dict(settings=PROD, now=at(11, 10, 40), src=payload(tmp, "stale", HOT, "10:00:00"), state=s2), 0, False),
        ("有反應", "觸發", "真實快照 12-11 17:10（門檻 ±2%）：4 檔超標",
         dict(settings=ALLDAY, now=at(11, 17, 10), src=LIVE, state=s3), 4, False),
        ("沒反應", "去重", "同一份資料 5 分鐘後再跑：不重複發",
         dict(settings=ALLDAY, now=at(11, 17, 10), src=LIVE, state=s3), 0, False),
        ("有反應", "擴大再通知(1/2)", "平日 10:01：0050 +3.00% 首次超標",
         dict(settings=PROD, now=at(11, 10, 1), src=payload(tmp, "hot", HOT, "10:00:00"), state=s2), 1, False),
        ("有反應", "擴大再通知(2/2)", "10:06 擴大到 +3.60%（≥ 上次 +0.5）→ 再發一次",
         dict(settings=PROD, now=at(11, 10, 6), src=payload(tmp, "hotter", HOTTER, "10:05:00"), state=s2), 1, False),
        ("有反應", "收盤前日報", "平日 13:30、今天都沒觸發 → 發「每日狀態報告」",
         dict(settings=PROD, now=at(11, 13, 30), src=payload(tmp, "calm1329", CALM, "13:29:00"), state=s1), 1, False),
        ("沒反應", "收盤前日報(已發過警示)", "今天 10:01 發過警示 → 13:30 不發日報",
         dict(settings=PROD, now=at(11, 13, 30), src=payload(tmp, "calm1329b", CALM, "13:29:00"), state=s2), 0, False),
        ("錯誤", "缺 webhook", "正式模式沒設定 webhook → 直接報錯（exit 1），不會默默不發",
         dict(settings=PROD, now=at(11, 10, 1), src=payload(tmp, "hot2", HOT, "10:00:00"),
              state=str(Path(tmp) / "s4"), webhook=""), 0, True),
    ]


def run_all():
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for group, name, desc, kw, expected, expect_error in scenarios(tmp):
            captured = []
            error = None
            try:
                summary = run(settings_path=kw["settings"], watchlist_path=WATCH, now=kw["now"],
                              source_file=kw["src"], state_dir=kw["state"],
                              webhook=kw.get("webhook", FAKE_HOOK),
                              sender=lambda url, msg: captured.append(msg) or True)
            except Exception as exc:  # noqa: BLE001 - scenario records the error
                summary, error = None, str(exc)
            ok = (error is not None) == expect_error and len(captured) == expected
            results.append(dict(group=group, name=name, desc=desc, now=kw["now"].strftime("%m-%d %a %H:%M"),
                                expected=expected, got=len(captured), ok=ok, error=error,
                                summary=summary, messages=captured))
    return results


def md(text):
    """Escape, then render the bits of Discord markdown the bot uses (**bold**, `code`)."""
    out = html.escape(str(text))
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`(.+?)`", r"<code>\1</code>", out)
    return out.replace("\n", "<br>")


def embed_html(msg):
    e = msg["embeds"][0]
    color = f"#{e.get('color', 0):06x}"
    fields = "".join(
        f"<div class='f{' inl' if f.get('inline') else ''}'><b>{html.escape(f['name'])}</b>"
        f"<span>{md(f['value'])}</span></div>"
        for f in e.get("fields", []))
    desc = f"<p>{md(e['description'])}</p>" if e.get("description") else ""
    return (f"<div class='embed' style='border-left-color:{color}'><div class='t'>{html.escape(e['title'])}</div>"
            f"{desc}<div class='fields'>{fields}</div><div class='ft'>{html.escape(e['footer']['text'])}</div></div>")


def render_html(results):
    rows = "".join(
        f"<tr><td><span class='tag {r['group']}'>{r['group']}</span></td><td>{html.escape(r['name'])}</td>"
        f"<td>{r['now']}</td><td>{html.escape(r['desc'])}</td><td>{r['expected']}</td><td>{r['got']}</td>"
        f"<td>{'✅' if r['ok'] else '❌'}{'<br><small>' + html.escape(r['error']) + '</small>' if r['error'] else ''}</td></tr>"
        for r in results)
    previews = "".join(
        f"<h3>{html.escape(r['name'])} → {len(r['messages'])} 則</h3>" + "".join(embed_html(m) for m in r["messages"])
        for r in results if r["messages"])
    passed = sum(r["ok"] for r in results)
    return f"""<!DOCTYPE html><html lang="zh-Hant"><meta charset="utf-8"><title>ETF bot 情境測試</title>
<style>
body{{font:14px/1.5 -apple-system,"PingFang TC",sans-serif;background:#1e1f22;color:#dbdee1;margin:24px;max-width:1100px}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:16px;margin:28px 0 8px}} h3{{font-size:14px;color:#b5bac1;margin:18px 0 6px}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #3f4147;padding:6px 8px;text-align:left;vertical-align:top}}
th{{color:#949ba4;font-weight:600;white-space:nowrap}} code{{background:#1e1f22;padding:0 4px;border-radius:3px}} small{{color:#f0b232}}
.tag{{white-space:nowrap;padding:1px 6px;border-radius:4px;font-size:12px}} .有反應{{background:#1f5f3a}} .沒反應{{background:#3f4147}} .錯誤{{background:#7a2b2b}}
.embed{{background:#2b2d31;border-left:4px solid;border-radius:4px;padding:10px 14px;margin:6px 0;max-width:620px}}
.t{{font-weight:700;color:#fff;margin-bottom:6px}} .fields{{display:flex;flex-wrap:wrap;gap:6px 18px}}
.f{{flex:1 1 100%}} .f.inl{{flex:1 1 30%}} .f b{{display:block;font-size:12px;color:#fff}} .ft{{font-size:11px;color:#949ba4;margin-top:8px}}
</style>
<h1>ETF Premium Alert Bot — 情境測試</h1>
<div>產生時間 {datetime.now(TPE):%Y-%m-%d %H:%M:%S} 台北 · 每個情境都跑真的 run()，時鐘與資料固定 · <b>{passed}/{len(results)} 通過</b></div>
<h2>情境總表（預期/實際＝bot 會發出的訊息數）</h2>
<table><tr><th>類型</th><th>情境</th><th>模擬時間</th><th>說明</th><th>預期</th><th>實際</th><th>結果</th></tr>{rows}</table>
<h2>bot 會發出的訊息預覽</h2>{previews}
</html>"""


def keychain_webhook():
    url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if url:
        return url
    out = subprocess.run(["security", "find-generic-password", "-a", "etf-alert-bot", "-s", "discord-webhook", "-w"],
                         capture_output=True, text=True)
    return out.stdout.strip()


def test_tag(msg):
    msg = copy.deepcopy(msg)
    e = msg["embeds"][0]
    if not e["title"].startswith("[測試用]"):
        e["title"] = "[測試用] " + e["title"]
    e["footer"]["text"] += " • 情境測試"
    return msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="write HTML report here")
    ap.add_argument("--send", action="store_true",
                    help="post one alert + the daily report, tagged [測試用], to the real webhook")
    args = ap.parse_args()

    results = run_all()
    for r in results:
        print(f"{'✅' if r['ok'] else '❌'} [{r['group']}] {r['name']:<16} {r['now']}  預期 {r['expected']} 實際 {r['got']}"
              + (f"  ({r['error']})" if r["error"] else ""))
    if args.html:
        Path(args.html).write_text(render_html(results), encoding="utf-8")
        print(f"HTML → {args.html}")
    ok = all(r["ok"] for r in results)

    if args.send:
        url = keychain_webhook()
        if not url:
            print("缺少 webhook：先執行 security add-generic-password -a etf-alert-bot -s discord-webhook -w")
            return 1
        by_name = {r["name"]: r for r in results}
        samples = [by_name["觸發"]["messages"][0], by_name["收盤前日報"]["messages"][0]]
        for m in samples:
            send_discord(url, test_tag(m))
        print(f"已送出 {len(samples)} 則 [測試用] 訊息到 Discord")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
