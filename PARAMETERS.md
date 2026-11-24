# ETF Premium Alert Bot - Required Parameters

## Environment Variables (`.env`)

| Variable | Required | Description | Example |
|----------|----------|-------------|---------|
| `DISCORD_WEBHOOK_URL` | **Yes** | Discord webhook URL for sending alerts | `https://discord.com/api/webhooks/...` |

## Configuration Files

### `config/settings.yaml`

| Parameter | Required | Type | Default | Description |
|-----------|----------|------|---------|-------------|
| `timezone` | Yes | string | `Asia/Taipei` | Timezone for timestamps |
| `source_url` | Yes | string | `https://mis.twse.com.tw/stock/data/all_etf.txt` | TWSE ETF data source URL |
| `referer` | Yes | string | `https://mis.twse.com.tw/stock/etf_nav.jsp` | HTTP Referer header for requests |
| `request_timeout_seconds` | Yes | int | `15` | HTTP request timeout |
| `premium_threshold` | Yes | float | `5.0` | Premium rate % to trigger alert (e.g., 5.0 = 5%) |
| `discount_threshold` | Yes | float | `-5.0` | Discount rate % to trigger alert (e.g., -5.0 = -5%) |
| `realert_step` | Yes | float | `1.0` | Rate step for re-alert (e.g., 1.0 = alert every 1% move) |
| `max_data_age_minutes` | Yes | int | `10` | Max age of data before skipping |
| `consistency_tolerance` | Yes | float | `0.05` | Tolerance for price consistency check |
| `market_open` | Yes | string | `08:50` | Market open time (HH:MM) |
| `market_close` | Yes | string | `13:35` | Market close time (HH:MM) |
| `dry_run` | Yes | bool | `false` | If true, log alerts without sending to Discord |
| `state_file` | Yes | string | `data/alert_state.json` | Path to persist alert state |

### `config/watchlist.yaml`

| Parameter | Required | Type | Default | Description |
|-----------|----------|------|---------|-------------|
| `mode` | Yes | string (`all` \| `custom`) | `all` | `all` = monitor all ETFs, `custom` = monitor only `symbols` |
| `symbols` | If mode=custom | list[string] | `[]` | List of ETF codes to monitor (e.g., `["009828", "009829"]`) |

## CLI Arguments

| Argument | Description |
|----------|-------------|
| `--dry-run` | Run without sending to Discord (logs alerts only) |
| `-v, --verbose` | Enable debug logging |

## Quick Start

```bash
# 1. Copy example env
cp .env.example .env

# 2. Edit .env with your Discord webhook
# DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# 3. Review config/settings.yaml and config/watchlist.yaml

# 4. Run (dry-run first to test)
uv run python -m etf_alert --dry-run

# 5. Run for real
uv run python -m etf_alert
```