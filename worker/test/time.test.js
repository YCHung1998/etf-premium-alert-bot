import { test } from "node:test";
import assert from "node:assert/strict";
import { taipeiDate, taipeiWeekday, snowflakeAtTaipeiMidnight, parseTickTickDate } from "../src/time.js";

test("Taipei date rolls over at 16:00 UTC", () => {
  assert.equal(taipeiDate(new Date("2026-12-14T15:59:59Z")), "2026-12-14");
  assert.equal(taipeiDate(new Date("2026-12-14T16:00:00Z")), "2026-12-15");
});

test("weekday is computed in Taipei time (Sunday 23:00 UTC = Monday Taipei)", () => {
  assert.equal(taipeiWeekday(new Date("2026-12-13T23:00:00Z")), 1);
});

test("snowflake for Taipei midnight decodes back to that instant", () => {
  const sf = BigInt(snowflakeAtTaipeiMidnight("2026-12-14"));
  const ms = Number((sf >> 22n) + 1420070400000n);
  assert.equal(new Date(ms).toISOString(), "2026-12-13T16:00:00.000Z");
});

test("TickTick +0000 offsets parse", () => {
  assert.equal(parseTickTickDate("2026-12-14T05:40:00+0000").toISOString(), "2026-12-14T05:40:00.000Z");
});
