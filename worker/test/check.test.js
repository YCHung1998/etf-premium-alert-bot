import { test } from "node:test";
import assert from "node:assert/strict";
import { classify, buildCheckMessage } from "../src/check.js";

const msg = (title, ts, authorId = "webhook9") => ({ timestamp: ts, author: { id: authorId }, embeds: [{ title }] });

test("counts today's alerts and daily report, ignores test, other days and own messages", () => {
  const ms = [
    msg("ETF Premium Alert｜高溢價警示 📈", "2026-12-14T01:03:00+00:00"),
    msg("ETF Premium Alert｜深度折價警示 📉", "2026-12-14T01:03:01+00:00"),
    msg("📊 ETF Premium Alert｜每日狀態報告", "2026-12-14T05:25:00+00:00"),
    msg("[測試用] ETF Premium Alert｜高溢價警示 📈", "2026-12-14T02:00:00+00:00"),
    msg("ETF Premium Alert｜高溢價警示 📈", "2026-12-13T10:00:00+00:00"), // yesterday Taipei
    msg("✅ ETF 監控每日驗收｜2026-12-14", "2026-12-14T05:40:00+00:00", "app1"), // ourselves
  ];
  assert.deepEqual(classify(ms, { date: "2026-12-14", selfId: "app1" }), { alerts: 2, heartbeat: 1, test: 1 });
});

test("ok message has ack + issue buttons carrying the date, no mention", () => {
  const m = buildCheckMessage("2026-12-14", { alerts: 3, heartbeat: 0, test: 0 }, "owner1");
  assert.match(m.embeds[0].title, /^✅/);
  const ids = m.components[0].components.map((b) => b.custom_id);
  assert.deepEqual(ids, ["ack:2026-12-14", "issue:2026-12-14"]);
  assert.equal(m.content, undefined);
  assert.deepEqual(m.allowed_mentions, { parse: [] });
});

test("nothing received today -> warning that pings the owner", () => {
  const m = buildCheckMessage("2026-12-14", { alerts: 0, heartbeat: 0, test: 2 }, "owner1");
  assert.match(m.embeds[0].title, /^⚠️/);
  assert.equal(m.content, "<@owner1>");
  assert.deepEqual(m.allowed_mentions, { users: ["owner1"] });
});
