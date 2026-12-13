#!/bin/bash
# Entry point for launchd (every 5 min). The bot itself skips outside
# Mon–Fri 08:50–13:35 Taipei, so the timer can stay simple.
#   Webhook: $DISCORD_WEBHOOK_URL, else macOS Keychain item
#            (account etf-alert-bot, service discord-webhook).
#   State:   $ETF_ALERT_STATE_DIR, else ~/Library/Application Support/etf-alert-bot
# Extra args are passed to `python -m etf_alert` (e.g. --dry-run).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
STATE_DIR="${ETF_ALERT_STATE_DIR:-$HOME/Library/Application Support/etf-alert-bot}"
if [ -z "${DISCORD_WEBHOOK_URL:-}" ]; then
  DISCORD_WEBHOOK_URL="$(security find-generic-password -a etf-alert-bot -s discord-webhook -w 2>/dev/null || true)"
  export DISCORD_WEBHOOK_URL
fi
exec uv run --frozen python -m etf_alert --state-dir "$STATE_DIR" "$@"
