import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { InteriorPage, InteriorSection, PageHero } from "@/components/InteriorPage";
import { ContentSkeleton, QueryErrorState } from "@/components/query/QueryStates";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSettings } from "@/hooks/use-settings";
import { getProgramSchedule, type ProgramScheduleResponse } from "@/lib/api";
import { toSiteCalendarDate } from "@/lib/date-time";
import { cn } from "@/lib/utils";
import FeatureDisabledPage from "@/pages/FeatureDisabledPage";

const CLASS_KEY = "preferredProgramClass";
const HOUR = "Час";
const EMPTY = new Set(["", "-", "–"]);

/** Today's column; at the weekend the week that comes starts with its first day. */
const todayIndex = (days: number) => {
  const weekday = (toSiteCalendarDate(new Date()) ?? new Date()).getDay();
  return weekday >= 1 && weekday <= days ? weekday - 1 : 0;
};

/** A phone has room for one day, so the days are buttons and today's is open. */
const DayList = ({ days, rows }: { days: string[]; rows: ProgramScheduleResponse["rows"] }) => {
  const [open, setOpen] = useState(() => todayIndex(days.length));
  const day = days[open] ?? days[0];
  const lessons = rows.filter((row) => !EMPTY.has((row[day] ?? "").trim()));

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
      <h2 className="mb-2 text-lg font-black">{day}</h2>
      {lessons.length ? (
        <ol className="divide-y divide-border">
          {lessons.map((row) => (
            <li key={row[HOUR]} className="flex items-center gap-3 py-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-sm font-black text-primary"><span className="sr-only">Час </span>{row[HOUR]}</span>
              <span className="min-w-0 text-sm font-medium [overflow-wrap:anywhere]">{row[day]}</span>
            </li>
          ))}
        </ol>
      ) : <p className="py-6 text-center text-sm text-muted-foreground">Няма часове в този ден.</p>}
    </div>
  );
};

const Schedule = () => {
  const [chosen, setChosen] = useState(() => localStorage.getItem(CLASS_KEY) ?? "");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["program"],
    queryFn: getProgramSchedule,
    staleTime: 10 * 60 * 1000,
  });

  if (isLoading) return <ContentSkeleton variant="detail" label="Зареждане на програмата" />;
  if (error || !data) return <QueryErrorState title="Програмата не може да се зареди" message={error?.message} onRetry={() => void refetch()} />;

  const selected = data.classes.includes(chosen) ? chosen : data.classes[0] ?? "";
  const rows = data.rows.filter((row) => row["Клас"] === selected);
  const choose = (value: string) => {
    setChosen(value);
    localStorage.setItem(CLASS_KEY, value);
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-border/60 bg-gradient-to-r from-primary/10 to-transparent">
        <CardTitle className="flex flex-col items-start justify-between gap-4 md:flex-row md:items-center">
          <span>Програма за <span className="text-primary">{selected}</span></span>
          {data.classes.length > 0 && (
            <Select onValueChange={choose} value={selected}>
              <SelectTrigger aria-label="Изберете клас" className="w-full md:w-[200px]"><SelectValue placeholder="Избери клас" /></SelectTrigger>
              <SelectContent>{data.classes.map((name) => <SelectItem key={name} value={name}>{name}</SelectItem>)}</SelectContent>
            </Select>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent className="pt-5 sm:pt-6">
        {rows.length === 0 ? <p className="py-10 text-center text-muted-foreground">Няма програма за избрания клас.</p> : (
          <>
            <DayList days={data.headers.filter((header) => header !== HOUR && header !== "Клас")} rows={rows} />
            <div className="hidden overflow-x-auto sm:block">
              <Table>
                <TableHeader>
                  <TableRow>{data.headers.map((header) => <TableHead key={header} className="whitespace-nowrap">{header}</TableHead>)}</TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => <TableRow key={row[HOUR]}>{data.headers.map((header) => <TableCell key={header}>{row[header]}</TableCell>)}</TableRow>)}
                </TableBody>
              </Table>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
};

const Program = () => {
  const { settings } = useSettings();
  if (!settings.enable_program_page) return <FeatureDisabledPage />;

  return (
    <InteriorPage>
      <PageHero path="/program" art="schedule" />
      <InteriorSection><Schedule /></InteriorSection>
    </InteriorPage>
  );
};

export default Program;
