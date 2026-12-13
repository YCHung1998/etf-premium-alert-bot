import json
import time
import requests
import logging

logger = logging.getLogger(__name__)


def _rt(group, key):
    # TWSE mixes "rtCode"/"rtcode" and "rtMessage"/"rtmessage" across issuer groups.
    return group.get(key) if key in group else group.get(key.lower())


def normalize_payload(payload):
    """Return {"msgArray": [...]} for both TWSE formats.

    Old: {"msgArray": [...], "rtCode": "0000"}
    New: {"a1": [{"msgArray": [...], "rtCode": "0000"}, ...]} — one group per ETF issuer.
    Every group is read; reading only a1[0] monitors a handful of ETFs.
    """
    if not isinstance(payload, dict):
        raise ValueError("TWSE 回傳格式不符：不是 JSON 物件")
    if isinstance(payload.get("msgArray"), list):
        groups = [payload]
    elif isinstance(payload.get("a1"), list):
        groups = [g for g in payload["a1"] if isinstance(g, dict)]
    else:
        raise ValueError(f"TWSE 回傳格式不符：缺少 msgArray。Keys: {list(payload.keys())}")

    rows = []
    for group in groups:
        rt_code = _rt(group, "rtCode")
        if rt_code not in (None, "0000"):
            raise ValueError(f"TWSE 回傳錯誤狀態：{rt_code} {_rt(group, 'rtMessage') or ''}")
        msg = group.get("msgArray")
        if isinstance(msg, list):
            rows.extend(msg)
    if not rows:
        raise ValueError("TWSE 回傳 msgArray 為空")
    return {"msgArray": rows}


def load_payload_file(path):
    """Read a saved all_etf.txt snapshot (used for mock / offline runs)."""
    with open(path, "r", encoding="utf-8") as f:
        return normalize_payload(json.load(f))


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
            logger.debug("TWSE response status: %s, content-type: %s",
                         response.status_code, response.headers.get("Content-Type"))
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise ValueError(f"TWSE 回傳不是有效 JSON：{response.text[:200]}") from exc
            return normalize_payload(payload)
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            logger.warning("TWSE fetch attempt %d failed: %s", attempt + 1, exc)
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"TWSE 資料取得失敗，已重試 {retries} 次：{last_error}") from last_error
