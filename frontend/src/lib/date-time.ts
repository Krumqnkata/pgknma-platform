export const SITE_TIME_ZONE = "Europe/Sofia";

type DateValue = Date | number | string;

const DEFAULT_DATE_OPTIONS: Intl.DateTimeFormatOptions = {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
};

const DEFAULT_DATE_TIME_OPTIONS: Intl.DateTimeFormatOptions = {
  ...DEFAULT_DATE_OPTIONS,
  hour: "2-digit",
  minute: "2-digit",
};

function asValidDate(value: DateValue): Date | null {
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatSiteDate(
  value: DateValue,
  options: Intl.DateTimeFormatOptions = DEFAULT_DATE_OPTIONS,
): string {
  const date = asValidDate(value);
  if (!date) return "";
  return new Intl.DateTimeFormat("bg-BG", {
    ...options,
    timeZone: SITE_TIME_ZONE,
  }).format(date);
}

const SHORT_MONTHS = ["яну", "фев", "март", "апр", "май", "юни", "юли", "авг", "сеп", "окт", "ное", "дек"];

/** „дек“. The browsers write „12“ for a short month in Bulgarian. */
export const shortMonth = (value: DateValue): string => SHORT_MONTHS[Number(siteDateKey(value).slice(5, 7)) - 1] ?? "";

export function formatSiteDateTime(
  value: DateValue,
  options: Intl.DateTimeFormatOptions = DEFAULT_DATE_TIME_OPTIONS,
): string {
  return formatSiteDate(value, options);
}

const DAY = 86_400_000;

/** „преди 4 часа“, „вчера“, and after a week the day itself: „14 декември“. */
export function siteTimeAgo(value: DateValue, now: Date = new Date()): string {
  const date = asValidDate(value);
  if (!date) return "";
  const words = new Intl.RelativeTimeFormat("bg", { numeric: "auto" });
  const minutes = Math.min(-1, Math.round((date.getTime() - now.getTime()) / 60_000));
  if (minutes > -60) return words.format(minutes, "minute");
  const days = Math.round((Date.parse(siteDateKey(date)) - Date.parse(siteDateKey(now))) / DAY);
  if (days === 0) return words.format(Math.trunc(minutes / 60), "hour");
  if (days > -7) return words.format(days, "day");
  const thisYear = siteDateKey(date).slice(0, 4) === siteDateKey(now).slice(0, 4);
  return formatSiteDate(date, { day: "numeric", month: "long", ...(thisYear ? {} : { year: "numeric" }) });
}

export function siteDateKey(value: DateValue): string {
  const date = asValidDate(value);
  if (!date) return "";

  const parts = new Intl.DateTimeFormat("en-CA", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: SITE_TIME_ZONE,
  }).formatToParts(date);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

export function toSiteCalendarDate(value: DateValue): Date | null {
  const key = siteDateKey(value);
  if (!key) return null;
  const [year, month, day] = key.split("-").map(Number);
  return new Date(year, month - 1, day, 12);
}
