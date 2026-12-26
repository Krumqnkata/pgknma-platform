import { useState, type SyntheticEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Github } from "lucide-react";

import { PageEyebrow } from "@/components/InteriorPage";
import { SiteText } from "@/components/pencil/SiteText";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { useSiteContent } from "@/hooks/use-site-content";
import { getCodeActivity, type CodeActivity as Activity } from "@/lib/api";
import { formatSiteDate, shortMonth, siteTimeAgo } from "@/lib/date-time";
import type { TeamMember } from "@/lib/site-content";
import { cn } from "@/lib/utils";

const DAY = 86_400_000;
/** A whole year does not fit on a phone: there the first half is hidden. */
const HALF = 26;
const COLOURS = ["bg-foreground/[0.08]", "bg-primary/30", "bg-primary/55", "bg-primary/80", "bg-primary"];
const colourOf = (count: number) => COLOURS[[0, 2, 5, 11].filter((most) => count > most).length];
const inWords = (count: number) => (count === 0 ? "без промени" : count === 1 ? "1 промяна" : `${count} промени`);
const number = (value: number) => value.toLocaleString("bg-BG");

/** The months above the squares, from the week `from` on. */
const Months = ({ dates, from, className }: { dates: Date[]; from: number; className: string }) => {
  const weeks = Math.ceil(dates.length / 7) - from;
  return (
    <div className={cn("relative mb-1.5 h-4 text-xs text-muted-foreground", className)}>
      {dates.map((date, index) => date.getUTCDate() === 1 && index >= from * 7 && (
        <span key={index} className="absolute" style={{ left: `${((Math.floor(index / 7) - from) / weeks) * 100}%` }}>{shortMonth(date)}</span>
      ))}
    </div>
  );
};

/** A square for each day of the last year, as in GitHub. The line below says what is in the touched one. */
const WorkDays = ({ from, days }: Pick<Activity, "from" | "days">) => {
  const [chosen, setChosen] = useState<number | null>(null);
  const dates = days.map((_, index) => new Date(Date.parse(from) + index * DAY));
  const most = days.indexOf(Math.max(...days));
  const dayOf = (index: number, weekday?: "long") => formatSiteDate(dates[index], { day: "numeric", month: "long", weekday });
  const choose = ({ target }: SyntheticEvent) => {
    const day = (target as HTMLElement).dataset.day;
    if (day) setChosen(Number(day));
  };
  const summary = `Най-много промени за ден: ${days[most]}, на ${dayOf(most)}.`;

  return (
    <div>
      <div aria-hidden="true">
        <Months dates={dates} from={0} className="max-sm:hidden" />
        <Months dates={dates} from={HALF} className="sm:hidden" />
      </div>
      <div
        role="img"
        aria-label={`Промените в кода по дни за последната година. ${summary}`}
        onPointerOver={choose}
        onPointerDown={choose}
        className="grid auto-cols-fr grid-flow-col grid-rows-7 gap-[3px]"
      >
        {days.map((count, index) => (
          <span
            key={index}
            data-day={index}
            className={cn("aspect-square rounded-[3px]", colourOf(count), index < HALF * 7 && "max-sm:hidden", index === chosen && "ring-2 ring-foreground/70")}
          />
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 text-sm text-muted-foreground">
        <p className="tabular-nums">{chosen === null ? summary : `${dayOf(chosen, "long")}: ${inWords(days[chosen])}`}</p>
        <p className="flex items-center gap-1.5" aria-hidden="true">
          по-малко {COLOURS.map((colour) => <span key={colour} className={cn("h-3 w-3 rounded-[3px]", colour)} />)} повече
        </p>
      </div>
    </div>
  );
};

/** „Крум /@Krumqnkata/“ -> „Крум“; somebody who is not on the page has only the name from GitHub. */
const personOf = (login: string, members: TeamMember[]) => {
  const member = members.find(({ github }) => github.toLowerCase().replace(/\/$/, "").endsWith(`/${login.toLowerCase()}`));
  return { name: member?.name.replace(/\s*\/.*\/\s*$/, "") || login, picture: member?.picture };
};

/** A change leaves the main line, somebody works on it, and it comes back: this is drawn at the left of each. */
const Changes = ({ repository, changes }: Pick<Activity, "repository" | "changes">) => {
  const { members } = useSiteContent().team;
  return (
    <ol>
      {changes.map(({ number: id, title, author, at, added, removed, files }) => {
        const { name, picture } = personOf(author, members);
        return (
          <li key={id} className="relative pb-7 pl-14">
            <span className="absolute inset-y-0 left-2 w-0.5 bg-primary/30" aria-hidden="true" />
            <span className="absolute bottom-3 left-2 top-[0.6875rem] w-6 rounded-r-2xl border-2 border-l-0 border-primary/30" aria-hidden="true" />
            <span className="absolute left-0.5 top-1.5 h-3.5 w-3.5 rounded-full border-2 border-card bg-primary" aria-hidden="true" />
            <Avatar className="absolute left-5 top-[calc(50%-0.75rem)] h-6 w-6 border-2 border-card" aria-hidden="true">
              <AvatarImage src={picture || undefined} alt="" />
              <AvatarFallback className="bg-secondary text-[0.625rem] font-bold">{name[0]?.toUpperCase()}</AvatarFallback>
            </Avatar>
            <a
              href={`https://github.com/${repository}/pull/${id}`}
              target="_blank"
              rel="noopener noreferrer"
              lang={/[а-я]/i.test(title) ? undefined : "en"}
              className="font-bold leading-snug underline-offset-4 hover:text-primary hover:underline"
            >
              {title}
            </a>
            <p className="mt-1 flex flex-wrap gap-x-3 text-sm text-muted-foreground">
              <span>{name}, {siteTimeAgo(at)}</span>
              <span className="tabular-nums">
                <span className="font-semibold text-emerald-700 dark:text-emerald-400">+{number(added)}</span>{" "}
                <span className="font-semibold text-rose-700 dark:text-rose-400">−{number(removed)}</span>
                {" "}реда в {files === 1 ? "1 файл" : `${number(files)} файла`}
              </span>
            </p>
          </li>
        );
      })}
    </ol>
  );
};

/** „Какво се прави по сайта“ in the page of the team, read by the server from GitHub (blog/code_activity.py). */
export const CodeActivity = () => {
  const { code_show: shown } = useSiteContent().team;
  const { data } = useQuery({ queryKey: ["code-activity"], queryFn: getCodeActivity, enabled: shown, staleTime: 5 * 60_000 });
  if (!shown || !data) return null;

  const numbers = [[data.commits, "промени в кода"], [data.merged, "приети заявки"], [data.days_of_work, "дни работа"]] as const;
  return (
    <section aria-labelledby="code-activity" className="mx-auto mb-16 max-w-[63rem] rounded-3xl border border-border/70 bg-card p-5 shadow-sm sm:p-8 lg:p-10">
      <div className="mb-8 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-2xl">
          <PageEyebrow><SiteText doc="team" at="code_label" /></PageEyebrow>
          <h2 id="code-activity" className="mt-3 text-balance text-2xl font-black tracking-tight sm:text-4xl"><SiteText doc="team" at="code_title" /></h2>
          <p className="mt-2 text-pretty leading-relaxed text-muted-foreground"><SiteText doc="team" at="code_text" long /></p>
        </div>
        <Button asChild variant="outline" className="shrink-0 rounded-xl">
          <a href={`https://github.com/${data.repository}`} target="_blank" rel="noopener noreferrer">
            <Github className="mr-2 h-4 w-4" aria-hidden="true" /><SiteText doc="team" at="code_button" />
          </a>
        </Button>
      </div>

      <WorkDays from={data.from} days={data.days} />

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div>
          <h3 className="mb-5 text-lg font-bold">Последно прието</h3>
          <Changes repository={data.repository} changes={data.changes} />
          {data.changes.some(({ translated }) => translated) && <p className="text-xs text-muted-foreground">Английските заглавия са преведени от ИИ.</p>}
        </div>
        <div className="space-y-8">
          <dl className="grid grid-cols-3 gap-4 lg:grid-cols-1">
            {numbers.map(([value, label]) => (
              <div key={label} className="flex flex-col-reverse justify-end">
                <dt className="text-sm leading-snug text-muted-foreground">{label}</dt>
                <dd className="text-3xl font-black tabular-nums tracking-tight">{number(value)}</dd>
              </div>
            ))}
          </dl>
          <div>
            <h3 className="mb-3 text-lg font-bold">На какво е написан</h3>
            <ul className="space-y-2.5">
              {data.languages.map(({ name, share }) => (
                <li key={name} className="grid grid-cols-[5.5rem_1fr_2.5rem] items-center gap-3 text-sm">
                  <span>{name}</span>
                  <span className="h-1.5 overflow-hidden rounded-full bg-foreground/[0.08]" aria-hidden="true"><span className="block h-full rounded-full bg-primary" style={{ width: `${share}%` }} /></span>
                  <span className="text-right tabular-nums text-muted-foreground">{Math.round(share)}%</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
};
