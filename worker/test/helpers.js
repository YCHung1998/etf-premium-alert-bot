// Shared test helpers: a fake fetch router, Ed25519 signing, ctx stub.
export const ENV = {
  DISCORD_APPLICATION_ID: "app1",
  DISCORD_PUBLIC_KEY: "", // filled by makeKeys()
  DISCORD_CHANNEL_ID: "chan1",
  DISCORD_BOT_TOKEN: "bot-secret",
  OWNER_USER_ID: "owner1",
  TICKTICK_TOKEN: "tt-secret",
  TICKTICK_PROJECT_ID: "proj1",
  TICKTICK_TASK_TITLE: "ETF 監控正常執行",
  ADMIN_TOKEN: "admin-secret",
};

const hex = (buf) => Buffer.from(buf).toString("hex");

export async function makeKeys() {
  const kp = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const pub = hex(await crypto.subtle.exportKey("raw", kp.publicKey));
  return { kp, pub };
}

export async function signedRequest(kp, bodyObj, { tamper = false } = {}) {
  const body = JSON.stringify(bodyObj);
  const ts = "1765680000";
  const sig = hex(await crypto.subtle.sign({ name: "Ed25519" }, kp.privateKey, new TextEncoder().encode(ts + body)));
  return new Request("https://w.example/interactions", {
    method: "POST",
    headers: { "x-signature-ed25519": sig, "x-signature-timestamp": ts, "content-type": "application/json" },
    body: tamper ? body.replace("}", ',"x":1}') : body,
  });
}

export function ctxStub() {
  const pending = [];
  return { pending, waitUntil(p) { pending.push(p); }, async settle() { await Promise.all(pending); } };
}

// Route table: [{method, match: RegExp, reply: (url, init) => {status, body}}]; records every call.
export function installFetch(routes) {
  const calls = [];
  const orig = globalThis.fetch;
  globalThis.fetch = async (input, init = {}) => {
    const url = String(input);
    const method = (init.method || "GET").toUpperCase();
    calls.push({ method, url, init, body: init.body ? JSON.parse(init.body) : undefined });
    const r = routes.find((x) => x.method === method && x.match.test(url));
    if (!r) return new Response(`no route ${method} ${url}`, { status: 599 });
    const { status = 200, body = null } = r.reply(url, init, calls) ?? {};
    return new Response(body === null ? "" : JSON.stringify(body), { status });
  };
  return { calls, restore() { globalThis.fetch = orig; } };
}
