#!/bin/bash
# Manage the local 5-minute timer (macOS launchd user agent).
# launchd jobs cannot read ~/Documents (macOS privacy/TCC → exit 126), so `install`
# deploys the committed HEAD (git archive) to ~/Library/Application Support/etf-alert-bot/app
# and runs from there. Re-run `install` after pulling to deploy new code.
#   scripts/launchd/install.sh install [bot args...]   e.g. install --dry-run
#   scripts/launchd/install.sh uninstall
#   scripts/launchd/install.sh status
# Env: ETF_ALERT_LABEL (default local.etf-alert-bot), ETF_ALERT_INTERVAL (default 300 s)
set -euo pipefail
LABEL="${ETF_ALERT_LABEL:-local.etf-alert-bot}"
INTERVAL="${ETF_ALERT_INTERVAL:-300}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
APP_ROOT="${ETF_ALERT_APP_ROOT:-$HOME/Library/Application Support/etf-alert-bot}"
REPO="$APP_ROOT/app"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/$LABEL.log"
DOMAIN="gui/$(id -u)"

xml() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

write_plist() {
  local args="" a
  for a in /bin/bash "$REPO/scripts/run_scheduled.sh" "$@"; do
    args+="    <string>$(printf '%s' "$a" | xml)</string>"$'\n'
  done
  mkdir -p "$(dirname "$PLIST")" "$(dirname "$LOG")"
  cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
$args  </array>
  <key>WorkingDirectory</key><string>$(printf '%s' "$REPO" | xml)</string>
  <key>StartInterval</key><integer>$INTERVAL</integer>
  <key>RunAtLoad</key><true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin</string>
  </dict>
  <key>StandardOutPath</key><string>$(printf '%s' "$LOG" | xml)</string>
  <key>StandardErrorPath</key><string>$(printf '%s' "$LOG" | xml)</string>
</dict>
</plist>
PLIST
  plutil -lint "$PLIST" >/dev/null
}

case "${1:-}" in
  install)
    shift
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -rf "$REPO.new" && mkdir -p "$REPO.new"
    git -C "$SRC" archive HEAD | tar -x -C "$REPO.new"
    git -C "$SRC" rev-parse --short HEAD > "$REPO.new/DEPLOYED_COMMIT"
    rm -rf "$REPO" && mv "$REPO.new" "$REPO"
    (cd "$REPO" && uv sync --frozen -q)   # after the move: the venv records its path
    write_plist "$@"
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "installed $LABEL (every ${INTERVAL}s), code $(cat "$REPO/DEPLOYED_COMMIT") → $REPO"
    echo "log: $LOG"
    ;;
  uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "removed $LABEL (state/app kept in $APP_ROOT)"
    ;;
  status)
    launchctl print "$DOMAIN/$LABEL" 2>/dev/null | grep -E "state|last exit code|runs" || echo "$LABEL not loaded"
    [ -f "$REPO/DEPLOYED_COMMIT" ] && echo "deployed commit: $(cat "$REPO/DEPLOYED_COMMIT")"
    [ -f "$LOG" ] && tail -5 "$LOG"
    ;;
  *) sed -n '2,10p' "$0"; exit 2 ;;
esac
