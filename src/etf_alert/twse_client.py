import json
import time
import requests

def fetch_all_etfs(url: str, referer: str, timeout: int = 15, retries: int = 3):
    headers = {
        "User-Agent": "Mozilla/5.0 ETF-Premium-Alert-Bot/1.0",
        "Referer": referer,
        "Accept": "application/json,text/plain,*/*",
        "Cache-Control": "no-cache",
    }
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise ValueError(f"TWSE 回傳不是有效 JSON：{response.text[:200]}") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("msgArray"), list):
                raise ValueError("TWSE 回傳缺少 msgArray，可能是端點格式變更")
            if payload.get("rtCode") not in (None, "0000"):
                raise ValueError(f"TWSE 回傳錯誤狀態：{payload.get('rtCode')} {payload.get('rtMessage')}")
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"TWSE 資料取得失敗，已重試 {retries} 次：{last_error}") from last_error
