import { formatSiteDate, formatSiteDateTime, siteDateKey } from "@/lib/date-time";

interface EventPeriod {
  start_datetime: string;
  end_datetime: string | null;
}

const siteTime = (value: string) => new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "Europe/Sofia",
}).format(new Date(value));

/** An event without an end lasts until the end of its first day only when it has no hour (00:00). */
const isAllDayStart = (value: string) => siteTime(value) === "00:00";

/** „24.12.2026 – 03.01.2027“, and only one date for an event of one day. */
export const eventDates = (event: EventPeriod) => {
  const first = formatSiteDate(event.start_datetime);
  const last = event.end_datetime ? formatSiteDate(event.end_datetime) : first;
  return last === first ? first : `${first} – ${last}`;
};

/** „Цял ден“ in place of „00:00 – 23:59“. */
export const eventHours = (event: EventPeriod) => {
  const hour = (value: string) => formatSiteDateTime(value, { hour: "2-digit", minute: "2-digit" });
  if (isAllDayStart(event.start_datetime) && (!event.end_datetime || ["23:59", "00:00"].includes(siteTime(event.end_datetime)))) return "Цял ден";
  return event.end_datetime && event.end_datetime !== event.start_datetime
    ? `${hour(event.start_datetime)} – ${hour(event.end_datetime)}`
    : hour(event.start_datetime);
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

/** Opens the event in Google Calendar, ready to be saved. Whole days end on the day after the last one there. */
export function googleCalendarUrl(event: EventPeriod & { title: string; location: string }, description: string, address: string): string {
  const moment = (value: string | number) => new Date(value).toISOString().replace(/[-:]|\.\d+/g, "");
  let dates: string;
  if (isAllDayStart(event.start_datetime)) {
    const after = new Date(`${lastDayKey(event)}T12:00:00Z`);
    after.setUTCDate(after.getUTCDate() + 1);
    dates = `${siteDateKey(event.start_datetime)}/${after.toISOString().slice(0, 10)}`.replace(/-/g, "");
  } else {
    dates = `${moment(event.start_datetime)}/${moment(event.end_datetime ?? new Date(event.start_datetime).getTime() + 3_600_000)}`;
  }
  const details = `${description.slice(0, 800)}\n\n${address}`;
  return `https://calendar.google.com/calendar/render?${new URLSearchParams({ action: "TEMPLATE", text: event.title, dates, details, location: event.location, ctz: "Europe/Sofia" })}`;
}
