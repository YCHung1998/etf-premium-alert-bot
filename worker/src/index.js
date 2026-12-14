// etf-ack: Discord button → TickTick tick, plus a 13:40 weekday check-in post.
import { verifyDiscordRequest, listMessagesAfter, postMessage, editOriginal } from "./discord.js";
import { classify, buildCheckMessage, ackButton, issueButton } from "./check.js";
import { ackForDate } from "./ticktick.js";
import { taipeiDate, taipeiWeekday, snowflakeAtTaipeiMidnight, DATE_RE } from "./time.js";

const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
const log = (o) => console.log(JSON.stringify(o));

export async function runDailyCheck(env, now, { date: forced } = {}) {
  const date = forced ?? taipeiDate(now);
  const messages = await listMessagesAfter(env, env.DISCORD_CHANNEL_ID, snowflakeAtTaipeiMidnight(date));
  const counts = classify(messages, { date, selfId: env.DISCORD_APPLICATION_ID });
  const posted = await postMessage(env, env.DISCORD_CHANNEL_ID, buildCheckMessage(date, counts, env.OWNER_USER_ID));
  log({ msg: "daily_check", date, ...counts, messageId: posted?.id });
  return { date, counts, messageId: posted?.id };
}

function withVerdict(message, text, components) {
  const embed = structuredClone(message?.embeds?.[0] ?? { title: "ETF 監控每日驗收" });
  embed.fields = [...(embed.fields ?? []).filter((f) => f.name !== "驗收"), { name: "驗收", value: text }];
  return { embeds: [embed], components };
}

const VERDICT = {
  done: (r) => [`✅ Eason 已確認 • TickTick 已打勾${r.next ? `（下一次 ${r.next}）` : ""}`, []],
  already: (r) => [`☑️ TickTick 這天已經打勾過了（下一次 ${r.next}）`, []],
  behind: (r) => [`⏸ TickTick 上還有 ${r.due} 沒處理，這次沒打勾；請先到 TickTick 處理那天。`, null],
  notfound: () => ["❓ TickTick 找不到「ETF 監控正常執行」，沒打勾。", null],
  unchanged: (r) => [`❓ TickTick 回應成功但日期沒往後（仍是 ${r.next}），請到 TickTick 確認。`, null],
};

async function processClick(env, interaction, action, date) {
  const msg = interaction.message;
  const both = [{ type: 1, components: [ackButton(date), issueButton(date)] }];
  let payload;
  if (action === "issue") {
    payload = withVerdict(msg, "⚠️ Eason 標記有問題 • TickTick 沒打勾。修好後可再按 ✅。", [{ type: 1, components: [ackButton(date)] }]);
  } else {
    try {
      const r = await ackForDate(env, date);
      const [text, comps] = VERDICT[r.result](r);
      payload = withVerdict(msg, text, comps ?? both);
      log({ msg: "ack", date, ...r });
    } catch (err) {
      log({ msg: "ack_failed", date, error: String(err?.message ?? err) });
      payload = withVerdict(msg, `❌ 打勾失敗：${String(err?.message ?? err).slice(0, 180)}。可再按一次重試。`, both);
    }
  }
  await editOriginal(interaction.application_id, interaction.token, payload);
}

async function handleInteraction(request, env, ctx) {
  const { ok, body } = await verifyDiscordRequest(request, env.DISCORD_PUBLIC_KEY);
  if (!ok) return new Response("bad signature", { status: 401 });
  const i = JSON.parse(body);
  if (i.type === 1) return json({ type: 1 });
  if (i.type !== 3) return json({ error: "unsupported" }, 400);

  const [action, date] = String(i.data?.custom_id ?? "").split(":");
  if (!["ack", "issue"].includes(action) || !DATE_RE.test(date ?? "")) return json({ error: "bad custom_id" }, 400);

  const userId = i.member?.user?.id ?? i.user?.id;
  if (userId !== env.OWNER_USER_ID) {
    return json({ type: 4, data: { content: "只有 Eason 可以按這個按鈕。", flags: 64 } });
  }
  ctx.waitUntil(processClick(env, i, action, date).catch((err) => log({ msg: "edit_failed", error: String(err?.message ?? err) })));
  return json({ type: 6 });
}

async function sha256(s) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
}

async function bearerOk(request, secret) {
  if (!secret) return false;
  const given = (request.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  const [a, b] = await Promise.all([sha256(given), sha256(secret)]);
  let diff = 0;
  for (let k = 0; k < a.length; k++) diff |= a[k] ^ b[k];
  return diff === 0 && given.length > 0;
}

async function handleAdminCheck(request, env) {
  if (!(await bearerOk(request, env.ADMIN_TOKEN))) return new Response("unauthorized", { status: 401 });
  const body = request.headers.get("content-type")?.includes("json") ? await request.json() : {};
  if (body.date !== undefined && !DATE_RE.test(body.date)) return json({ error: "bad date" }, 400);
  return json(await runDailyCheck(env, new Date(), { date: body.date }));
}

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    try {
      if (request.method === "POST" && pathname === "/interactions") return await handleInteraction(request, env, ctx);
      if (request.method === "POST" && pathname === "/admin/check") return await handleAdminCheck(request, env);
      if (request.method === "GET" && pathname === "/") return new Response("etf-ack ok");
      return new Response("not found", { status: 404 });
    } catch (err) {
      log({ msg: "unhandled", path: pathname, error: String(err?.message ?? err) });
      return new Response("error", { status: 500 });
    }
  },

  async scheduled(controller, env, ctx) {
    const now = new Date(controller.scheduledTime);
    const wd = taipeiWeekday(now);
    if (wd === 0 || wd === 6) return;
    ctx.waitUntil(runDailyCheck(env, now).catch((err) => log({ msg: "daily_check_failed", error: String(err?.message ?? err) })));
  },
};
