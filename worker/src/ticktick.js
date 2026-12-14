// TickTick Open API: tick today's occurrence of the recurring check task.
import { parseTickTickDate, taipeiDate } from "./time.js";

const TT = "https://api.ticktick.com/open/v1";

async function tt(env, path, method = "GET") {
  const res = await fetch(`${TT}${path}`, {
    method, headers: { Authorization: `Bearer ${env.TICKTICK_TOKEN}`, "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`TickTick ${method} ${path} → ${res.status}`);
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

async function findTask(env) {
  const data = await tt(env, `/project/${env.TICKTICK_PROJECT_ID}/data`);
  return (data?.tasks ?? []).find((t) => t.title === env.TICKTICK_TASK_TITLE && t.status !== 2) ?? null;
}

const dueDay = (task) => taipeiDate(parseTickTickDate(task.dueDate));

/**
 * Complete the occurrence due on `date` (Taipei). Never ticks a different day.
 * done | already (next occurrence is later) | behind (an older day is still open) | notfound | unchanged
 */
export async function ackForDate(env, date) {
  const task = await findTask(env);
  if (!task) return { result: "notfound" };
  const due = dueDay(task);
  if (due > date) return { result: "already", next: due };
  if (due < date) return { result: "behind", due };
  await tt(env, `/project/${env.TICKTICK_PROJECT_ID}/task/${task.id}/complete`, "POST");
  const after = await findTask(env);
  const next = after ? dueDay(after) : null;
  if (next !== null && next <= date) return { result: "unchanged", next };
  return { result: "done", next };
}
