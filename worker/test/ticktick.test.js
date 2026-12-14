import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { ackForDate } from "../src/ticktick.js";
import { ENV, installFetch } from "./helpers.js";

let f;
afterEach(() => f?.restore());

const projectData = (dueDate, extra = []) => ({
  tasks: [{ id: "t1", projectId: "proj1", title: "ETF 監控正常執行", dueDate, status: 0 }, ...extra],
});

test("due today -> completes it and reports the next occurrence", async () => {
  let due = "2026-12-14T05:40:00+0000";
  f = installFetch([
    { method: "GET", match: /\/project\/proj1\/data$/, reply: () => ({ body: projectData(due) }) },
    { method: "POST", match: /\/project\/proj1\/task\/t1\/complete$/, reply: () => { due = "2026-12-15T05:40:00+0000"; return { body: null }; } },
  ]);
  const r = await ackForDate(ENV, "2026-12-14");
  assert.deepEqual(r, { result: "done", next: "2026-12-15" });
  assert.equal(f.calls.filter((c) => c.method === "POST").length, 1);
  assert.equal(f.calls[0].init.headers.Authorization, "Bearer tt-secret");
});

test("already advanced past the date -> no second completion", async () => {
  f = installFetch([{ method: "GET", match: /\/data$/, reply: () => ({ body: projectData("2026-12-15T05:40:00+0000") }) }]);
  assert.deepEqual(await ackForDate(ENV, "2026-12-14"), { result: "already", next: "2026-12-15" });
  assert.equal(f.calls.length, 1);
});

test("an older day still open -> refuses, so it never ticks the wrong day", async () => {
  f = installFetch([{ method: "GET", match: /\/data$/, reply: () => ({ body: projectData("2026-12-11T05:40:00+0000") }) }]);
  assert.deepEqual(await ackForDate(ENV, "2026-12-14"), { result: "behind", due: "2026-12-11" });
  assert.equal(f.calls.length, 1);
});

test("task missing -> notfound", async () => {
  f = installFetch([{ method: "GET", match: /\/data$/, reply: () => ({ body: { tasks: [] } }) }]);
  assert.deepEqual(await ackForDate(ENV, "2026-12-14"), { result: "notfound" });
});

test("complete accepted but due date did not move -> unchanged (flags a non-recurring surprise)", async () => {
  f = installFetch([
    { method: "GET", match: /\/data$/, reply: () => ({ body: projectData("2026-12-14T05:40:00+0000") }) },
    { method: "POST", match: /\/complete$/, reply: () => ({ body: null }) },
  ]);
  assert.deepEqual(await ackForDate(ENV, "2026-12-14"), { result: "unchanged", next: "2026-12-14" });
});

test("TickTick HTTP error surfaces as an exception without the token", async () => {
  f = installFetch([{ method: "GET", match: /\/data$/, reply: () => ({ status: 401, body: { error: "unauthorized" } }) }]);
  await assert.rejects(ackForDate(ENV, "2026-12-14"), (e) => /401/.test(e.message) && !/tt-secret/.test(e.message));
});
