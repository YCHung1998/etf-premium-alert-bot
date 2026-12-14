import { test, before, afterEach } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";
import { ENV, makeKeys, signedRequest, ctxStub, installFetch } from "./helpers.js";

let keys, env, f;
before(async () => { keys = await makeKeys(); env = { ...ENV, DISCORD_PUBLIC_KEY: keys.pub }; });
afterEach(() => f?.restore());

const click = (customId, userId = "owner1") => ({
  type: 3, application_id: "app1", token: "itok",
  member: { user: { id: userId } },
  data: { custom_id: customId },
  message: { id: "m1", embeds: [{ title: "✅ ETF 監控每日驗收｜2026-12-14", fields: [] }] },
});

test("bad signature -> 401, nothing else happens", async () => {
  f = installFetch([]);
  const res = await worker.fetch(await signedRequest(keys.kp, { type: 1 }, { tamper: true }), env, ctxStub());
  assert.equal(res.status, 401);
  assert.equal(f.calls.length, 0);
});

test("missing signature headers -> 401", async () => {
  const req = new Request("https://w.example/interactions", { method: "POST", body: "{}" });
  assert.equal((await worker.fetch(req, env, ctxStub())).status, 401);
});

test("PING -> PONG", async () => {
  const res = await worker.fetch(await signedRequest(keys.kp, { type: 1 }), env, ctxStub());
  assert.deepEqual(await res.json(), { type: 1 });
});

test("someone else clicks -> ephemeral refusal, TickTick untouched", async () => {
  f = installFetch([]);
  const res = await worker.fetch(await signedRequest(keys.kp, click("ack:2026-12-14", "intruder")), env, ctxStub());
  const j = await res.json();
  assert.equal(j.type, 4);
  assert.equal(j.data.flags, 64);
  assert.equal(f.calls.length, 0);
});

test("owner clicks ack -> deferred update, TickTick completed, message edited with buttons removed", async () => {
  let due = "2026-12-14T05:40:00+0000";
  f = installFetch([
    { method: "GET", match: /api\.ticktick\.com\/open\/v1\/project\/proj1\/data$/, reply: () => ({ body: { tasks: [{ id: "t1", title: "ETF 監控正常執行", dueDate: due, status: 0 }] } }) },
    { method: "POST", match: /\/task\/t1\/complete$/, reply: () => { due = "2026-12-15T05:40:00+0000"; } },
    { method: "PATCH", match: /discord\.com\/api\/v10\/webhooks\/app1\/itok\/messages\/@original$/, reply: () => ({ body: {} }) },
  ]);
  const ctx = ctxStub();
  const res = await worker.fetch(await signedRequest(keys.kp, click("ack:2026-12-14")), env, ctx);
  assert.deepEqual(await res.json(), { type: 6 });
  await ctx.settle();
  const patch = f.calls.find((c) => c.method === "PATCH");
  assert.ok(patch, "message edited");
  assert.deepEqual(patch.body.components, []);
  const field = patch.body.embeds[0].fields.at(-1);
  assert.match(field.value, /TickTick 已打勾/);
  assert.match(field.value, /2026-12-15/);
});

test("owner clicks issue -> no TickTick call, message keeps only the ack button", async () => {
  f = installFetch([{ method: "PATCH", match: /@original$/, reply: () => ({ body: {} }) }]);
  const ctx = ctxStub();
  await worker.fetch(await signedRequest(keys.kp, click("issue:2026-12-14")), env, ctx);
  await ctx.settle();
  assert.equal(f.calls.filter((c) => c.url.includes("ticktick")).length, 0);
  const patch = f.calls.find((c) => c.method === "PATCH");
  assert.deepEqual(patch.body.components[0].components.map((b) => b.custom_id), ["ack:2026-12-14"]);
  assert.match(patch.body.embeds[0].fields.at(-1).value, /有問題/);
});

test("TickTick failure -> message says so and keeps the buttons for a retry", async () => {
  f = installFetch([
    { method: "GET", match: /ticktick/, reply: () => ({ status: 500, body: {} }) },
    { method: "PATCH", match: /@original$/, reply: () => ({ body: {} }) },
  ]);
  const ctx = ctxStub();
  await worker.fetch(await signedRequest(keys.kp, click("ack:2026-12-14")), env, ctx);
  await ctx.settle();
  const patch = f.calls.find((c) => c.method === "PATCH");
  assert.match(patch.body.embeds[0].fields.at(-1).value, /失敗/);
  assert.equal(patch.body.components[0].components.length, 2);
});

test("malformed custom_id -> 400", async () => {
  const res = await worker.fetch(await signedRequest(keys.kp, click("ack:not-a-date")), env, ctxStub());
  assert.equal(res.status, 400);
});

test("scheduled on a weekday -> reads today's channel messages and posts the check-in with buttons", async () => {
  f = installFetch([
    { method: "GET", match: /\/channels\/chan1\/messages\?/, reply: (url) => ({ body: url.includes("after=") && !url.includes("after=999") ? [
      { id: "999", timestamp: "2026-12-14T01:03:00+00:00", author: { id: "wh" }, embeds: [{ title: "ETF Premium Alert｜高溢價警示 📈" }] },
    ] : [] }) },
    { method: "POST", match: /\/channels\/chan1\/messages$/, reply: () => ({ body: { id: "new1" } }) },
  ]);
  const ctx = ctxStub();
  await worker.scheduled({ scheduledTime: Date.parse("2026-12-14T05:40:00Z"), cron: "40 5 * * MON-FRI" }, env, ctx);
  await ctx.settle();
  const post = f.calls.find((c) => c.method === "POST");
  assert.equal(post.init.headers.Authorization, "Bot bot-secret");
  assert.match(post.body.embeds[0].title, /^✅ ETF 監控每日驗收｜2026-12-14$/);
  assert.equal(post.body.components[0].components[0].custom_id, "ack:2026-12-14");
});

test("scheduled on a Saturday (Taipei) -> does nothing", async () => {
  f = installFetch([]);
  const ctx = ctxStub();
  await worker.scheduled({ scheduledTime: Date.parse("2026-12-19T05:40:00Z") }, env, ctx);
  await ctx.settle();
  assert.equal(f.calls.length, 0);
});

test("admin check needs the bearer token", async () => {
  f = installFetch([]);
  const bad = new Request("https://w.example/admin/check", { method: "POST", headers: { authorization: "Bearer nope" } });
  assert.equal((await worker.fetch(bad, env, ctxStub())).status, 401);
  const none = new Request("https://w.example/admin/check", { method: "POST" });
  assert.equal((await worker.fetch(none, env, ctxStub())).status, 401);
  assert.equal(f.calls.length, 0);
});

test("admin check with token posts a check-in for the given date", async () => {
  f = installFetch([
    { method: "GET", match: /\/messages\?/, reply: () => ({ body: [] }) },
    { method: "POST", match: /\/messages$/, reply: () => ({ body: { id: "new2" } }) },
  ]);
  const req = new Request("https://w.example/admin/check", {
    method: "POST", headers: { authorization: "Bearer admin-secret", "content-type": "application/json" },
    body: JSON.stringify({ date: "2026-12-14" }),
  });
  const res = await worker.fetch(req, env, ctxStub());
  assert.equal(res.status, 200);
  const j = await res.json();
  assert.equal(j.date, "2026-12-14");
  assert.equal(j.messageId, "new2");
});

test("unknown path -> 404", async () => {
  assert.equal((await worker.fetch(new Request("https://w.example/x"), env, ctxStub())).status, 404);
});
