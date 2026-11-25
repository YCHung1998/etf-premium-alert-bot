import time
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

def build_message(record, direction, threshold, is_test=False):
    """Build Discord embed message for ETF premium/discount alert."""
    is_premium = direction == "premium"
    label = "高溢價警示 📈" if is_premium else "深度折價警示 📉"
    color = 0x00FF7F if is_premium else 0xFF4444  # Green for premium, Red for discount
    rate = record["premium_rate"]
    
    # Add test prefix for test messages
    test_prefix = "[測試用] " if is_test else ""
    
    embed = {
        "title": f"{test_prefix}ETF Premium Alert｜{label}",
        "url": f"https://mis.twse.com.tw/stock/various-areas/etf-price/indicator-disclosure-etf?lang=zhHant",
        "color": color,
        "fields": [
            {
                "name": "ETF 代碼",
                "value": f"`{record['code']}`",
                "inline": True
            },
            {
                "name": "ETF 名稱",
                "value": record['name'],
                "inline": True
            },
            {
                "name": "折溢價率",
                "value": f"**{rate:+.2f}%**\n(觸發門檻 {threshold:+.2f}%)",
                "inline": True
            },
            {
                "name": "市價 / 淨值",
                "value": f"{record['market_price']:.4f} / {record['nav']:.4f}",
                "inline": True
            },
            {
                "name": "計算溢價率",
                "value": f"{record['calculated_rate']:+.2f}%",
                "inline": True
            },
            {
                "name": "資料時間",
                "value": f"{record['record_date']} {record['record_time']} (台北)",
                "inline": True
            }
        ],
        "footer": {
            "text": f"TWSE MIS • ETF Premium Alert Bot{' • Test Mode' if is_test else ''}",
            "icon_url": "https://www.twse.com.tw/favicon.ico"
        },
        "timestamp": datetime.now(ZoneInfo("Asia/Taipei")).isoformat()
    }
    
    return {"embeds": [embed]}


def build_heartbeat_message(date, market_open, market_close, total_checked, valid_count, threshold_pct):
    """Build Discord embed for daily heartbeat (no signals today)."""
    embed = {
        "title": "📊 ETF Premium Alert｜每日狀態報告",
        "url": "https://mis.twse.com.tw/stock/various-areas/etf-price/indicator-disclosure-etf?lang=zhHant",
        "color": 0x3498DB,  # Blue for info
        "description": f"**{date}** 盤中監控結束，今日無溢價/折價觸發訊號",
        "fields": [
            {
                "name": "📅 日期",
                "value": date,
                "inline": True
            },
            {
                "name": "⏰ 交易時段",
                "value": f"{market_open} - {market_close} (台北)",
                "inline": True
            },
            {
                "name": "📊 檢查統計",
                "value": f"總計 {total_checked} 檔 | 有效 {valid_count} 檔",
                "inline": True
            },
            {
                "name": "🎯 觸發門檻",
                "value": f"溢價 ≥ +{threshold_pct:.1f}% | 折價 ≤ -{threshold_pct:.1f}%",
                "inline": True
            },
            {
                "name": "📈 結果",
                "value": "✅ 系統正常運作\n📭 今日無符合門檻之 ETF",
                "inline": False
            }
        ],
        "footer": {
            "text": "TWSE MIS • ETF Premium Alert Bot • Daily Heartbeat",
            "icon_url": "https://www.twse.com.tw/favicon.ico"
        },
        "timestamp": datetime.now(ZoneInfo("Asia/Taipei")).isoformat()
    }
    
    return {"embeds": [embed]}


def build_simple_message(record, direction, threshold, is_test=False):
    """Build simple text fallback (for webhook compatibility)."""
    is_premium = direction == "premium"
    label = "高溢價警示" if is_premium else "深度折價警示"
    rate = record["premium_rate"]
    test_prefix = "[測試用] " if is_test else ""
    return (
        f"**{test_prefix}ETF Premium Alert｜{label}**\n"
        f"**{record['code']} {record['name']}**\n"
        f"折溢價：**{rate:+.2f}%**（本次觸發門檻 {threshold:+.2f}%）\n"
        f"市價：{record['market_price']:.4f}｜預估淨值：{record['nav']:.4f}\n"
        f"資料時間：{record['record_date']} {record['record_time']}（台北）\n"
        f"資料來源：[TWSE MIS](https://mis.twse.com.tw/stock/various-areas/etf-price/indicator-disclosure-etf?lang=zhHant)"
    )


def send_discord(webhook_url, content, timeout=10, retries=3):
    """Send message to Discord webhook. Supports both embed dict and plain text."""
    if not webhook_url:
        raise RuntimeError("缺少 DISCORD_WEBHOOK_URL")
    
    # Handle both embed dict and plain string
    if isinstance(content, dict) and "embeds" in content:
        payload = content
    else:
        payload = {"content": content}
    
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.post(webhook_url, json=payload, timeout=timeout)
            response.raise_for_status()
            return True
        except requests.RequestException as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Discord 發送失敗，已重試 {retries} 次：{last_error}") from last_error