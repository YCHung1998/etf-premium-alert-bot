#!/usr/bin/env bash
# Deploy etf-ack and wire it to Discord. Secrets come from macOS Keychain (account etf-alert-bot), never argv/output.
# Usage: worker/deploy.sh <discord_application_id> <discord_public_key> <owner_discord_user_id>
set -euo pipefail
cd "$(dirname "$0")"
[[ $# -eq 3 ]] || { echo "usage: $0 <application_id> <public_key> <owner_user_id>" >&2; exit 2; }
export APP_ID=$1 PUBKEY=$2 OWNER=$3
TT_PROJECT=${TT_PROJECT:-6b1bc71a8f08e60fe0e98cc0}   # TickTick「🤖 Agent 任務」
export TT_PROJECT

kc() { security find-generic-password -a etf-alert-bot -s "$1" -w; }
BOT=$(kc discord-bot-token); TT=$(kc ticktick-api-token); HOOK=$(kc discord-webhook); export BOT TT
if ! ADMIN=$(kc etf-ack-admin-token 2>/dev/null); then
  ADMIN=$(openssl rand -hex 24)
  security add-generic-password -a etf-alert-bot -s etf-ack-admin-token -w "$ADMIN"
fi
export ADMIN
# The alert webhook tells us which channel to watch and post in.
CHAN=$(curl -fsS "$HOOK" | python3 -c 'import sys,json; print(json.load(sys.stdin)["channel_id"])'); export CHAN

echo "== 1/4 deploy"
out=$(npx wrangler deploy 2>&1) || { echo "$out"; exit 1; }
URL=$(grep -oE 'https://[a-z0-9.-]+\.workers\.dev' <<<"$out" | head -1)
[[ -n $URL ]] || { echo "$out"; echo "no workers.dev URL found" >&2; exit 1; }
echo "   $URL"

echo "== 2/4 secrets"
python3 -c 'import json,os; print(json.dumps({
 "DISCORD_APPLICATION_ID":os.environ["APP_ID"], "DISCORD_PUBLIC_KEY":os.environ["PUBKEY"],
 "OWNER_USER_ID":os.environ["OWNER"], "DISCORD_CHANNEL_ID":os.environ["CHAN"],
 "TICKTICK_PROJECT_ID":os.environ["TT_PROJECT"], "DISCORD_BOT_TOKEN":os.environ["BOT"],
 "TICKTICK_TOKEN":os.environ["TT"], "ADMIN_TOKEN":os.environ["ADMIN"]}))' | npx wrangler secret bulk >/dev/null
echo "   8 secrets set"

echo "== 3/4 bot can see the channel"
curl -fsS -o /dev/null -w '   GET channel → %{http_code}\n' -H @- "https://discord.com/api/v10/channels/$CHAN" <<<"Authorization: Bot $BOT"

echo "== 4/4 Discord interactions endpoint (Discord PINGs it to validate)"
python3 -c 'import json,sys; print(json.dumps({"interactions_endpoint_url": sys.argv[1] + "/interactions"}))' "$URL" |
  curl -fsS -o /dev/null -w '   PATCH application → %{http_code}\n' -X PATCH -H 'Content-Type: application/json' -H @<(printf 'Authorization: Bot %s\n' "$BOT") --data @- https://discord.com/api/v10/applications/@me
echo "done: $URL"
