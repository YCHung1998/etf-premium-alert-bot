// Taipei (UTC+8, no DST) date helpers and Discord snowflake math.
const TPE_OFFSET_MS = 8 * 3600 * 1000;
const DISCORD_EPOCH = 1420070400000n;

const shifted = (d) => new Date(d.getTime() + TPE_OFFSET_MS);

/** YYYY-MM-DD in Taipei. */
export const taipeiDate = (d) => shifted(d).toISOString().slice(0, 10);

/** 0 = Sunday … 6 = Saturday, in Taipei. */
export const taipeiWeekday = (d) => shifted(d).getUTCDay();

/** Smallest snowflake at 00:00 Taipei of `date`, for `?after=` paging. */
export function snowflakeAtTaipeiMidnight(date) {
  const ms = BigInt(Date.parse(`${date}T00:00:00+08:00`));
  return ((ms - DISCORD_EPOCH) << 22n).toString();
}

/** TickTick returns offsets like +0000; normalise to +00:00 before parsing. */
export const parseTickTickDate = (s) => new Date(String(s).replace(/([+-]\d{2})(\d{2})$/, "$1:$2"));

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
