// Daily check-in: count what the alert bot posted today, build the message with buttons.
import { taipeiDate } from "./time.js";

const ALERT_MARK = "ETF Premium Alert｜";
const HEARTBEAT_MARK = "每日狀態報告";
const TEST_PREFIX = "[測試用]";

export function classify(messages, { date, selfId }) {
  const out = { alerts: 0, heartbeat: 0, test: 0 };
  for (const m of messages) {
    if (m.author?.id === selfId) continue;
    if (taipeiDate(new Date(m.timestamp)) !== date) continue;
    for (const e of m.embeds ?? []) {
      const title = e.title ?? "";
      if (!title.includes(ALERT_MARK)) continue;
      if (title.startsWith(TEST_PREFIX)) out.test++;
      else if (title.includes(HEARTBEAT_MARK)) out.heartbeat++;
      else out.alerts++;
    }
  }
  return out;
}

export const ackButton = (date) => ({ type: 2, style: 3, label: "✅ 正確，打勾", custom_id: `ack:${date}` });
export const issueButton = (date) => ({ type: 2, style: 4, label: "⚠️ 有問題", custom_id: `issue:${date}` });

export function buildCheckMessage(date, counts, ownerId) {
  const ok = counts.alerts + counts.heartbeat > 0;
  const msg = {
    embeds: [{
      title: `${ok ? "✅" : "⚠️"} ETF 監控每日驗收｜${date}`,
      color: ok ? 0x2ecc71 : 0xf39c12,
      description: ok
        ? "今天 bot 有正常發訊息。確認沒問題就按「✅ 正確，打勾」，會自動勾掉 TickTick 的「ETF 監控正常執行」。"
        : "今天 #etf-premium **沒有收到任何警示或收盤前日報**，系統可能沒在跑：請檢查 Mac launchd / GitHub Actions。",
      fields: [
        { name: "警示", value: `${counts.alerts} 則`, inline: true },
        { name: "收盤前日報", value: counts.heartbeat > 0 ? "有" : "無", inline: true },
      ],
      footer: { text: "13:40 自動驗收 • etf-ack" },
    }],
    components: [{ type: 1, components: [ackButton(date), issueButton(date)] }],
    allowed_mentions: { parse: [] },
  };
  if (!ok && ownerId) {
    msg.content = `<@${ownerId}>`;
    msg.allowed_mentions = { users: [ownerId] };
  }
  return msg;
}
