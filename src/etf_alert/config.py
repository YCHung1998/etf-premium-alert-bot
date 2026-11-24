from dataclasses import dataclass
from pathlib import Path
import os
import yaml

@dataclass
class Settings:
    timezone: str
    source_url: str
    referer: str
    request_timeout_seconds: int
    premium_threshold: float
    discount_threshold: float
    realert_step: float
    max_data_age_minutes: int
    consistency_tolerance: float
    market_open: str
    market_close: str
    dry_run: bool
    state_file: str

def load_yaml(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def load_settings(path="config/settings.yaml") -> Settings:
    raw = load_yaml(path)
    return Settings(**raw)

def load_watchlist(path="config/watchlist.yaml"):
    raw = load_yaml(path)
    mode = raw.get("mode", "all")
    if mode not in {"all", "custom"}:
        raise ValueError("watchlist.mode 必須是 all 或 custom")
    symbols = {str(x).strip() for x in raw.get("symbols", [])}
    return mode, symbols

def webhook_url():
    return os.getenv("DISCORD_WEBHOOK_URL", "").strip()
