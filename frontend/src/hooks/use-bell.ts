import { useEffect, useState } from "react";

import { useSiteContent } from "@/hooks/use-site-content";
import { bellAt, lessonsOn, siteMinutes, type SchoolDay } from "@/lib/bell";
import { siteDateKey } from "@/lib/date-time";

const MINUTE = 60_000;

/** Now, looked at again in every whole minute, because the bell rings only then. */
const useMinute = () => {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    let timer = 0;
    const wait = () => { timer = window.setTimeout(look, MINUTE - (Date.now() % MINUTE) + 20); };
    const look = () => { window.clearTimeout(timer); setNow(new Date()); wait(); };
    const wake = () => { if (!document.hidden) look(); }; // a phone stops the clock of a page that is not seen
    wait();
    document.addEventListener("visibilitychange", wake);
    return () => { window.clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
  }, []);

  return now;
};

/** The bell today. `taught`: the numbers of the lessons that a class has on a day; without it the whole school is meant. */
export const useBell = (day: SchoolDay | undefined, taught?: (date: string) => number[]) => {
  const { lessons: kept } = useSiteContent();
  const now = useMinute();
  const today = siteDateKey(now);
  if (day?.date !== today) return null; // an answer from yesterday, until the new one comes

  const on = (date: string) => {
    const { lessons, isShort } = lessonsOn(kept, date);
    const numbers = taught?.(date);
    return { lessons: numbers ? lessons.filter(({ number }) => numbers.includes(number)) : lessons, isShort };
  };
  const { lessons, isShort } = on(today);
  const minutes = siteMinutes(now);
  const next = day.next ? { date: day.next, isTomorrow: siteDateKey(now.getTime() + 24 * 60 * MINUTE) === day.next, first: on(day.next).lessons[0] } : null;
  return { off: day.off, hasLessons: !day.off && lessons.length > 0, lessons, isShort, minutes, bell: bellAt(lessons, minutes), next };
};

export type BellToday = NonNullable<ReturnType<typeof useBell>>;
