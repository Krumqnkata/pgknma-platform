/**
 * When the bell rings. The times are „Кой час кога е“ in the admin. Whether there are lessons today is
 * known by the server (blog/school_day.py), because it has the calendar.
 */
import type * as Api from "@/lib/api-types";
import { SITE_TIME_ZONE } from "@/lib/date-time";
import type { SiteContent } from "@/lib/site-content";

/** `off`: why there are no lessons today, or empty. `next`: the next day with lessons. */
export type SchoolDay = Api.SchoolDay;
/** Minutes after midnight. */
export interface Lesson { number: number; start: number; end: number }

export type Bell =
  | { now: "lesson" | "break" | "before"; /** This one, or the one that comes. */ lesson: Lesson; left: number }
  | { now: "over" };

const CLOCK = /^([01]\d|2[0-3]):[0-5]\d$/;
const minutesOf = (clock: string) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3));

export const clockOf = (minutes: number) => [Math.floor(minutes / 60), minutes % 60].map((part) => String(part).padStart(2, "0")).join(":");

/** The lessons on a day („2027-02-05“), and whether they are the shortened ones. */
export const lessonsOn = ({ times, short, short_days }: SiteContent["lessons"], day: string) => {
  const isShort = short.length > 0 && short_days.some((row) => row.day <= day && day <= (row.until || row.day));
  const lessons = (isShort ? short : times)
    .map(({ start, end }, index) => ({ number: index + 1, start, end }))
    .filter(({ start, end }) => CLOCK.test(start) && CLOCK.test(end) && start < end) // in the form of the admin they are still being typed
    .map(({ number, start, end }): Lesson => ({ number, start: minutesOf(start), end: minutesOf(end) }));
  return { lessons, isShort };
};

/** How many minutes have passed since midnight in the school, wherever the visitor is. */
export const siteMinutes = (now: Date) => {
  const parts = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: SITE_TIME_ZONE }).formatToParts(now);
  const [hour, minute] = ["hour", "minute"].map((name) => Number(parts.find(({ type }) => type === name)?.value));
  return hour * 60 + minute + now.getSeconds() / 60;
};

export const bellAt = (lessons: Lesson[], minutes: number): Bell => {
  const lesson = lessons.find(({ end }) => minutes < end);
  if (!lesson) return { now: "over" };
  if (minutes >= lesson.start) return { now: "lesson", lesson, left: Math.ceil(lesson.end - minutes) };
  return { now: lesson === lessons[0] ? "before" : "break", lesson, left: Math.ceil(lesson.start - minutes) };
};

export const minutesInWords = (count: number) => `${count} ${count === 1 ? "минута" : "минути"}`;
