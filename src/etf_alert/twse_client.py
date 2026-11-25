import json
import time
import requests
import logging

logger = logging.getLogger(__name__)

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
            
            # Log response for debugging
            logger.debug("TWSE response status: %s, content-type: %s", response.status_code, response.headers.get('Content-Type'))
            logger.debug("TWSE response preview: %s", response.text[:500])
            
            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise ValueError(f"TWSE 回傳不是有效 JSON：{response.text[:200]}") from exc
            
            # Handle new TWSE format: {"a1": [{"msgArray": [...], "rtCode": "...", ...}]}
            msg_array = None
            if isinstance(payload, dict):
                # Old format: {"msgArray": [...], "rtCode": "..."}
                if isinstance(payload.get("msgArray"), list):
                    msg_array = payload["msgArray"]
                # New format: {"a1": [{"msgArray": [...], "rtCode": "...", ...}]}
                elif isinstance(payload.get("a1"), list) and payload["a1"]:
                    first = payload["a1"][0]
                    if isinstance(first.get("msgArray"), list):
                        msg_array = first["msgArray"]
            
            if msg_array is None:
                logger.error("TWSE unexpected payload keys: %s", list(payload.keys()) if isinstance(payload, dict) else 'non-dict')
                raise ValueError(f"TWSE 回傳格式不符：缺少 msgArray。Keys: {list(payload.keys()) if isinstance(payload, dict) else 'non-dict'}")
            
            # Validate rtCode from either format
            rt_code = None
            if isinstance(payload, dict):
                if payload.get("rtCode") not in (None, "0000"):
                    rt_code = payload.get("rtCode")
                elif isinstance(payload.get("a1"), list) and payload["a1"]:
                    rt_code = payload["a1"][0].get("rtCode")
            
            if rt_code and rt_code != "0000":
                rt_msg = payload.get("rtMessage") or (payload["a1"][0].get("rtMessage") if payload.get("a1") else "")
                raise ValueError(f"TWSE 回傳錯誤狀態：{rt_code} {rt_msg}")
            
            # Return normalized payload with msgArray at root for parser compatibility
            return {"msgArray": msg_array}
            
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            logger.warning("TWSE fetch attempt %d failed: %s", attempt + 1, exc)
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"TWSE 資料取得失敗，已重試 {retries} 次：{last_error}") from last_error