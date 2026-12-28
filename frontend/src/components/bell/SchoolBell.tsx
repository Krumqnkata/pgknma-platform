import type { ReactNode } from "react";

import { SiteArt } from "@/components/art/SiteArt";
import type { BellToday } from "@/hooks/use-bell";
import { clockOf, minutesInWords, type Lesson } from "@/lib/bell";
import { formatSiteDate } from "@/lib/date-time";
import { cn } from "@/lib/utils";

/** The whole day on one line: the breaks are as wide as they are long. */
const DayLine = ({ lessons, minutes }: { lessons: Lesson[]; minutes: number }) => {
  const first = lessons[0].start;
  const whole = lessons[lessons.length - 1].end - first;
  const part = (length: number) => `${(length / whole) * 100}%`;
  const isDuring = minutes >= first && minutes < first + whole;

  return (
    <div aria-hidden="true" className="relative mt-5 h-[3.4rem] sm:mt-6">
      {lessons.map(({ number, start, end }) => {
        const done = Math.min(1, Math.max(0, (minutes - start) / (end - start)));
        const isNow = done > 0 && done < 1;
        return (
          <div key={number} className="absolute top-0" style={{ left: part(start - first), width: part(end - start) }}>
            <div className={cn("relative h-8 overflow-hidden rounded-md bg-muted", isNow && "ring-2 ring-primary ring-offset-1 ring-offset-card")}>
              <div className={cn("absolute inset-y-0 left-0", isNow ? "bg-primary/35" : "bg-primary/20")} style={{ width: `${done * 100}%` }} />
              <span className={cn("relative flex h-full items-center justify-center text-sm font-black", !isNow && "text-muted-foreground")}>{number}</span>
            </div>
            <span className="mt-1.5 block text-[0.6875rem] font-medium leading-none tabular-nums text-muted-foreground">{clockOf(start)}</span>
          </div>
        );
      })}
      {isDuring && <span className="absolute -top-1.5 h-11 w-0.5 -translate-x-1/2 rounded-full bg-primary" style={{ left: part(minutes - first) }} />}
    </div>
  );
};

/** „До звънеца остават 7 минути“, for one class. `subjectOf`: what it has today in the lesson with this number. */
const SchoolBell = ({ found, subjectOf }: { found: BellToday; subjectOf: (number: number) => string }) => {
  const { bell, hasLessons, lessons, isShort, minutes, next, off } = found;

  let main: ReactNode = "Днес няма часове";
  let note = off && `${off[0].toUpperCase()}${off.slice(1)}. `;
  if (hasLessons && bell.now !== "over") {
    const { lesson, left } = bell;
    const words = <strong className="whitespace-nowrap font-black text-primary">{minutesInWords(left)}</strong>;
    const name = `${lesson.number}. час`;
    const subject = subjectOf(lesson.number);
    if (bell.now === "lesson") main = <>До звънеца {left === 1 ? "остава" : "остават"} {words}</>;
    else if (bell.now === "break") main = <>Междучасие, {name} почва след {words}</>;
    else main = left > 90 ? <>Часовете почват в <strong className="font-black text-primary">{clockOf(lesson.start)}</strong></> : <>Часовете почват след {words}</>;
    // In a break the number of the lesson is already in the line above.
    note = `${bell.now === "break" ? subject || name : `${name}${subject && `: ${subject}`}`}, ${bell.now === "lesson" ? `до ${clockOf(lesson.end)}` : `от ${clockOf(lesson.start)}`}`;
  } else {
    if (hasLessons) [main, note] = ["Часовете за днес свършиха", ""];
    if (next) {
      const from = next.first ? ` от ${clockOf(next.first.start)}` : "";
      note += next.isTomorrow ? `Утре има часове${from}.` : `Следващият учебен ден е ${formatSiteDate(`${next.date}T10:00:00Z`, { weekday: "long", day: "numeric", month: "long" })}${from && `,${from}`}.`;
    }
  }

  return (
    <section aria-label="Звънецът" className="mb-6 rounded-xl border bg-card p-5 text-card-foreground shadow-sm sm:p-6">
      <div className="flex items-center gap-4">
        <SiteArt name="bell" className="h-12 w-12 shrink-0 sm:h-14 sm:w-14" />
        <div className="min-w-0">
          <p className="text-balance text-xl font-bold leading-tight sm:text-2xl">{main}</p>
          {note && <p className="mt-1 text-sm text-muted-foreground [overflow-wrap:anywhere] sm:text-base">{note}</p>}
          {hasLessons && isShort && <p className="mt-1 text-sm font-bold">Днес часовете са намалени.</p>}
        </div>
      </div>
      {hasLessons && bell.now !== "over" && <DayLine lessons={lessons} minutes={minutes} />}
    </section>
  );
};

export default SchoolBell;
