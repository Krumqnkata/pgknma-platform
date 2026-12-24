import { siteDateKey } from "@/lib/date-time";

interface EventPeriod {
  start_datetime: string;
  end_datetime: string | null;
}

/** An event without an end lasts until the end of its first day only when it has no hour (00:00). */
const isAllDayStart = (value: string) => {
  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "Europe/Sofia",
  }).format(new Date(value));
  return time === "00:00";
};

const lastDayKey = (event: EventPeriod) => {
  const start = siteDateKey(event.start_datetime);
  const end = event.end_datetime ? siteDateKey(event.end_datetime) : start;
  return end > start ? end : start;
};

/** True on every day of the event, not only on the first one. `dayKey` is "yyyy-MM-dd". */
export const eventCoversDay = (event: EventPeriod, dayKey: string) =>
  siteDateKey(event.start_datetime) <= dayKey && dayKey <= lastDayKey(event);

/** Every day of the event as "yyyy-MM-dd". The cap protects the page from a mistyped year. */
export function eventDayKeys(event: EventPeriod, maxDays = 366): string[] {
  const last = lastDayKey(event);
  const [year, month, day] = siteDateKey(event.start_datetime).split("-").map(Number);
  const cursor = new Date(Date.UTC(year, month - 1, day));
  const keys: string[] = [];
  while (keys.length < maxDays) {
    const key = cursor.toISOString().slice(0, 10);
    if (!(key <= last)) break;
    keys.push(key);
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return keys;
}

/** Still running or in the future. All-day events stay visible until their day is over. */
export function isCurrentOrUpcoming(event: EventPeriod, now = Date.now()): boolean {
  if (event.end_datetime) return new Date(event.end_datetime).getTime() >= now;
  if (new Date(event.start_datetime).getTime() >= now) return true;
  return isAllDayStart(event.start_datetime) && siteDateKey(event.start_datetime) === siteDateKey(now);
}

