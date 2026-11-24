import time
import requests

def build_message(record, direction, threshold):
    label = "高溢價警示" if direction == "premium" else "深度折價警示"
    rate = record["premium_rate"]
    return (
        f"**ETF Premium Alert｜{label}**\n"
        f"**{record['code']} {record['name']}**\n"
        f"折溢價：**{rate:+.2f}%**（本次觸發門檻 {threshold:+.2f}%）\n"
        f"市價：{record['market_price']:.4f}｜預估淨值：{record['nav']:.4f}\n"
        f"資料時間：{record['record_date']} {record['record_time']}（台北）\n"
        f"資料來源：[TWSE MIS](https://mis.twse.com.tw/stock/various-areas/etf-price/indicator-disclosure-etf?lang=zhHant)"
    )

def send_discord(webhook_url, content, timeout=10, retries=3):
    if not webhook_url:
        raise RuntimeError("缺少 DISCORD_WEBHOOK_URL")
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.post(webhook_url, json={"content": content}, timeout=timeout)
            response.raise_for_status()
            return True
        except requests.RequestException as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Discord 發送失敗，已重試 {retries} 次：{last_error}") from last_error
