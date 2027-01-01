import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import SchoolBell from "@/components/bell/SchoolBell";
import { InteriorPage, InteriorSection, PageHero } from "@/components/InteriorPage";
import { ContentSkeleton, QueryErrorState } from "@/components/query/QueryStates";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useBell } from "@/hooks/use-bell";
import { useSiteContent } from "@/hooks/use-site-content";
import { getProgramSchedule, type ProgramScheduleResponse } from "@/lib/api";
import { clockOf, lessonsOn, type Lesson } from "@/lib/bell";
import { siteDateKey, toSiteCalendarDate } from "@/lib/date-time";
import { cn } from "@/lib/utils";

const CLASS_KEY = "preferredProgramClass";
const HOUR = "Час";
const EMPTY = new Set(["", "-", "–"]);

type Row = ProgramScheduleResponse["rows"][number];
const subjectIn = (row: Row, day: string) => {
  const subject = (row[day] ?? "").trim();
  return EMPTY.has(subject) ? "" : subject;
};

/** Today's column; at the weekend the week that comes starts with its first day. */
const todayIndex = (days: number) => {
  const weekday = (toSiteCalendarDate(new Date()) ?? new Date()).getDay();
  return weekday >= 1 && weekday <= days ? weekday - 1 : 0;
};

/** „08:00 – 08:45“. A lesson without a time in the admin has none here either. */
const LessonTime = ({ lessons, row, className }: { lessons: Lesson[]; row: Row; className?: string }) => {
  const lesson = lessons.find(({ number }) => String(number) === row[HOUR]);
  if (!lesson) return null;
  return (
    <span data-place={`lessons/times/${lesson.number - 1}`} className={cn("whitespace-nowrap text-xs font-medium tabular-nums text-muted-foreground", className)}>
      {clockOf(lesson.start)} – {clockOf(lesson.end)}
    </span>
  );
};

/** What is on now: the name of the day, its times, which can be shorter, and the number of the lesson. */
interface Today { day: string; lessons: Lesson[]; current?: string }
interface WeekProps { days: string[]; rows: Row[]; usual: Lesson[]; today: Today }

/** A phone has room for one day, so the days are buttons and today's is open. */
const DayList = ({ days, rows, usual, today }: WeekProps) => {
  const [open, setOpen] = useState(() => todayIndex(days.length));
  const day = days[open] ?? days[0];
  const isToday = day === today.day;
  const lessons = rows.filter((row) => subjectIn(row, day));

  return (
    <div className="sm:hidden">
      <div role="group" aria-label="Ден" className="mb-4 grid gap-1 rounded-xl bg-muted/60 p-1" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
        {days.map((name, index) => (
          <button
            key={name}
            type="button"
            aria-pressed={index === open}
            aria-label={name}
            onClick={() => setOpen(index)}
            className={cn("rounded-lg py-2.5 text-sm font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring", index === open ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}
          >
            {name.slice(0, 2)}
          </button>
        ))}
      </div>
      <h3 className="mb-2 text-lg font-black">{day}</h3>
      {lessons.length ? (
        <ol className="divide-y divide-border">
          {lessons.map((row) => {
            const isNow = isToday && row[HOUR] === today.current;
            return (
              <li key={row[HOUR]} aria-current={isNow ? "time" : undefined} className="flex items-center gap-3 py-3">
                <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-sm font-black", isNow ? "bg-primary text-primary-foreground" : "bg-primary/10 text-primary")}><span className="sr-only">Час </span>{row[HOUR]}</span>
                <span className={cn("min-w-0 flex-1 text-sm [overflow-wrap:anywhere]", isNow ? "font-bold" : "font-medium")}>{row[day]}</span>
                <LessonTime lessons={isToday ? today.lessons : usual} row={row} />
              </li>
            );
          })}
        </ol>
      ) : <p className="py-6 text-center text-sm text-muted-foreground">Няма часове в този ден.</p>}
    </div>
  );
};

const WeekTable = ({ days, rows, usual, today }: WeekProps) => (
  <div className="hidden overflow-x-auto sm:block">
    <Table>
      <TableHeader>
        <TableRow>{[HOUR, ...days].map((name) => <TableHead key={name} className={cn("whitespace-nowrap", name === today.day && "font-bold text-primary")}>{name}</TableHead>)}</TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row[HOUR]}>
            <TableCell>{row[HOUR]}<LessonTime lessons={usual} row={row} className="block" /></TableCell>
            {days.map((day) => {
              const isNow = day === today.day && row[HOUR] === today.current;
              return <TableCell key={day} aria-current={isNow ? "time" : undefined} className={cn(isNow && "bg-primary/10 font-bold")}>{row[day]}</TableCell>;
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  </div>
);

const ClassSchedule = ({ data }: { data: ProgramScheduleResponse }) => {
  const [chosen, setChosen] = useState(() => localStorage.getItem(CLASS_KEY) ?? "");
  const { lessons: times } = useSiteContent();
  const { classes = [], headers = [] } = data; // before the first timetable there is nothing in them
  const selected = classes.includes(chosen) ? chosen : classes[0] ?? "";
  const rows = (data.rows ?? []).filter((row) => row["Клас"] === selected);
  const days = headers.filter((header) => header !== HOUR && header !== "Клас");
  const dayName = (date: string) => days[new Date(`${date}T10:00:00Z`).getUTCDay() - 1] ?? "";

  const found = useBell(data.days?.[/^\d+/.exec(selected)?.[0] ?? ""], (date) => rows.filter((row) => subjectIn(row, dayName(date))).map((row) => Number(row[HOUR])));
  const date = siteDateKey(new Date());
  const today: Today = { day: dayName(date), lessons: lessonsOn(times, date).lessons };
  if (found?.hasLessons && found.bell.now === "lesson") today.current = String(found.bell.lesson.number);
  const week = { days, rows, usual: lessonsOn({ ...times, short_days: [] }, date).lessons, today };
  const subjectNow = (number: number) => subjectIn(rows.find((row) => row[HOUR] === String(number)) ?? {}, today.day);

  const choose = (value: string) => {
    setChosen(value);
    localStorage.setItem(CLASS_KEY, value);
  };

  return (
    <>
      {found && rows.length > 0 && <SchoolBell found={found} subjectOf={subjectNow} />}
      <Card className="overflow-hidden">
        <CardHeader className="border-b border-border/60 bg-gradient-to-r from-primary/10 to-transparent">
          <h2 className="flex flex-col items-start justify-between gap-4 text-xl font-bold leading-tight tracking-tight sm:text-2xl md:flex-row md:items-center">
            <span>Програма за <span className="text-primary">{selected}</span></span>
            {classes.length > 0 && (
              <Select onValueChange={choose} value={selected}>
                <SelectTrigger aria-label="Изберете клас" className="w-full md:w-[200px]"><SelectValue placeholder="Изберете клас" /></SelectTrigger>
                <SelectContent>{classes.map((name) => <SelectItem key={name} value={name}>{name}</SelectItem>)}</SelectContent>
              </Select>
            )}
          </h2>
        </CardHeader>
        <CardContent className="pt-5 sm:pt-6">
          {rows.length === 0 ? <p className="py-10 text-center text-muted-foreground">Няма програма за избрания клас.</p> : <><DayList {...week} /><WeekTable {...week} /></>}
        </CardContent>
      </Card>
    </>
  );
};

const Schedule = () => {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["program", siteDateKey(new Date())], // whether there are lessons is asked again on the next day
    queryFn: getProgramSchedule,
    staleTime: 10 * 60 * 1000,
  });

  if (isLoading) return <ContentSkeleton variant="detail" label="Зареждане на програмата" />;
  if (error || !data) return <QueryErrorState title="Програмата не може да се зареди" message={error?.message} onRetry={() => void refetch()} />;
  return <ClassSchedule data={data} />;
};

const Program = () => (
  <InteriorPage>
    <PageHero path="/program" art="schedule" />
    <InteriorSection><Schedule /></InteriorSection>
  </InteriorPage>
);

export default Program;
