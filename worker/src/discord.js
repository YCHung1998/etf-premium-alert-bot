// Discord: request signature check and the few REST calls we need.
const API = "https://discord.com/api/v10";

function hexToBytes(hex) {
  if (typeof hex !== "string" || hex.length % 2 !== 0 || !/^[0-9a-f]*$/i.test(hex)) throw new Error("bad hex");
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

/** Returns {ok, body}. Body is read once here so the caller can parse it. */
export async function verifyDiscordRequest(request, publicKeyHex) {
  const sig = request.headers.get("x-signature-ed25519");
  const ts = request.headers.get("x-signature-timestamp");
  const body = await request.text();
  if (!sig || !ts || !publicKeyHex) return { ok: false, body };
  try {
    const key = await crypto.subtle.importKey("raw", hexToBytes(publicKeyHex), { name: "Ed25519" }, false, ["verify"]);
    const ok = await crypto.subtle.verify({ name: "Ed25519" }, key, hexToBytes(sig), new TextEncoder().encode(ts + body));
    return { ok, body };
  } catch {
    return { ok: false, body };
  }
}

async function call(url, init) {
  const res = await fetch(url, init);
  if (!res.ok) {
    const detail = (await res.text()).slice(0, 200);
    throw new Error(`Discord ${init.method || "GET"} ${new URL(url).pathname.replace(/\/webhooks\/(\d+)\/[^/]+/, "/webhooks/$1/<token>")} → ${res.status} ${detail}`);
  }
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

const botHeaders = (env) => ({
  Authorization: `Bot ${env.DISCORD_BOT_TOKEN}`,
  "Content-Type": "application/json",
  "User-Agent": "DiscordBot (https://github.com/YCHung1998/etf-premium-alert-bot, 1.0)",
});

/** All messages after `afterId`, oldest-first, up to maxPages*100. */
export async function listMessagesAfter(env, channelId, afterId, maxPages = 10) {
  const all = [];
  let after = BigInt(afterId);
  for (let page = 0; page < maxPages; page++) {
    const batch = await call(`${API}/channels/${channelId}/messages?limit=100&after=${after}`, { method: "GET", headers: botHeaders(env) });
    if (!Array.isArray(batch) || batch.length === 0) break;
    all.push(...batch);
    const maxId = batch.reduce((m, x) => (BigInt(x.id) > m ? BigInt(x.id) : m), after);
    if (batch.length < 100 || maxId === after) break;
    after = maxId;
  }
  return all.sort((a, b) => (BigInt(a.id) < BigInt(b.id) ? -1 : 1));
}

export const postMessage = (env, channelId, payload) =>
  call(`${API}/channels/${channelId}/messages`, { method: "POST", headers: botHeaders(env), body: JSON.stringify(payload) });

/** Edit the message a component interaction came from (no bot token needed). */
export const editOriginal = (applicationId, interactionToken, payload) =>
  call(`${API}/webhooks/${applicationId}/${interactionToken}/messages/@original`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
