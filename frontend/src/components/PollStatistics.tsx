import { useState, type HTMLAttributes, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowRight, CheckCircle2, CircleHelp, Flame, Medal, Mountain, Sprout, Trophy, Users } from "lucide-react";

import SiteRoleBadge from "@/components/SiteRoleBadge";
import UserAvatar from "@/components/UserAvatar";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/hooks/use-auth";
import { getPollStatistics, type PollStatistics as Statistics } from "@/lib/api";
import { loginPath } from "@/lib/auth-paths";
import { formatSiteDate } from "@/lib/date-time";
import { publicProfilePath } from "@/lib/public-profile";
import { cn } from "@/lib/utils";

type Week = Statistics["weeks"][number];
type Numbers = NonNullable<Statistics["hardest"]>;

const share = (part: number, whole: number) => (whole ? Math.round((part / whole) * 100) : 0);
const count = (value: number) => value.toLocaleString("bg-BG");
const rightAnswers = (value: number) => `${count(value)} ${value === 1 ? "верен отговор" : "верни отговора"}`;
const shortDate = (value: string) => formatSiteDate(value, { day: "numeric", month: "short" });

const Card = ({ className, children, ...rest }: HTMLAttributes<HTMLElement>) => (
  <section className={cn("rounded-2xl border border-border/60 bg-card p-5 shadow-sm sm:p-6", className)} {...rest}>{children}</section>
);

/** A ratio against its whole: the track is a lighter step of the same colour. */
const Meter = ({ value, label }: { value: number; label: string }) => (
  <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value} className="h-2 overflow-hidden rounded-full bg-primary/15">
    <div className="h-full rounded-full bg-primary transition-[width] duration-700 motion-reduce:transition-none" style={{ width: `${value}%` }} />
  </div>
);

/** Three in a row also on a phone: there the words under the number stay out. */
const Tile = ({ label, value, note, icon: Icon, children }: { label: string; value: string; note?: string; icon: typeof Users; children?: ReactNode }) => (
  <Card className="flex min-w-0 flex-col gap-2 p-3 sm:gap-3 sm:p-6">
    <div className="flex items-start justify-between gap-2">
      <h3 className="text-xs font-medium leading-snug text-muted-foreground sm:text-sm">{label}</h3>
      <span className="hidden size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary sm:flex"><Icon className="size-5" aria-hidden="true" /></span>
    </div>
    <p className="text-2xl font-black tracking-tight sm:text-4xl">{value}</p>
    {note && <p className="-mt-1 hidden text-sm text-muted-foreground sm:block">{note}</p>}
    {children}
  </Card>
);

const Key = ({ className, children }: { className: string; children: ReactNode }) => (
  <span className="inline-flex items-center gap-1.5"><span className={cn("size-2.5 rounded-sm", className)} aria-hidden="true" />{children}</span>
);

const weekWords = (week: Week) => {
  const open = week.right_answers === null;
  const answers = `${count(week.answers)} ${week.answers === 1 ? "отговор" : "отговора"}`;
  return open ? `${answers} досега, въпросът още е отворен` : `${answers}, познали ${count(week.right_answers ?? 0)} (${share(week.right_answers ?? 0, week.answers)}%)`;
};

/** How many answered each of the last questions, and how many got it right. The open one is only counted. */
const Weeks = ({ weeks }: { weeks: Week[] }) => {
  const [shown, setShown] = useState<number | null>(null);
  const top = Math.max(1, ...weeks.map((week) => week.answers));
  const loudest = weeks.reduce((best, week, index) => (week.answers > weeks[best].answers ? index : best), 0);
  const hint = shown === null ? null : weeks[shown];

  return (
    <Card aria-labelledby="poll-weeks-title">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div>
          <h3 id="poll-weeks-title" className="text-lg font-bold">Седмица по седмица</h3>
          <p className="mt-1 text-sm text-muted-foreground">Колко души са отговорили на последните въпроси и колко са познали.</p>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <Key className="bg-primary">Познали</Key>
          <Key className="bg-muted-foreground/35">Не познали</Key>
          <Key className="bg-primary/25">Отворен въпрос</Key>
        </div>
      </div>

      <div className="relative mt-8">
        {hint && shown !== null && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-0 z-10 w-56 -translate-x-1/2 rounded-xl border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-lg"
            style={{ left: `clamp(7rem, ${((shown + 0.5) / weeks.length) * 100}%, calc(100% - 7rem))` }}
          >
            <p className="text-sm font-bold">{count(hint.answers)} <span className="font-normal text-muted-foreground">{hint.answers === 1 ? "отговор" : "отговора"}</span></p>
            {hint.right_answers !== null && <p><span className="font-semibold">{count(hint.right_answers)}</span> <span className="text-muted-foreground">познали · {share(hint.right_answers, hint.answers)}%</span></p>}
            <p className="mt-1 line-clamp-2 text-muted-foreground">{hint.title}</p>
          </div>
        )}
        <ol className="flex h-48 items-end gap-1.5 border-b border-border sm:gap-3" aria-label="Отговори по седмици">
          {weeks.map((week, index) => {
            const open = week.right_answers === null;
            const right = week.right_answers ?? 0;
            const labelled = index === loudest || index === weeks.length - 1;
            return (
              <li key={week.id} className="flex h-full min-w-0 flex-1 justify-center">
                <button
                  type="button"
                  aria-label={`${shortDate(week.start_date)}: ${week.title}. ${weekWords(week)}.`}
                  onPointerEnter={() => setShown(index)}
                  onPointerLeave={() => setShown(null)}
                  onFocus={() => setShown(index)}
                  onBlur={() => setShown(null)}
                  className="group flex h-full w-full flex-col items-center justify-end rounded-t-lg px-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {labelled && <span className="mb-1 text-xs font-semibold tabular-nums">{count(week.answers)}</span>}
                  <span
                    className={cn("flex w-full max-w-6 flex-col gap-[2px] transition-[height,opacity] duration-700 group-hover:opacity-80 motion-reduce:transition-none", shown !== null && shown !== index && "opacity-60")}
                    style={{ height: `${(week.answers / top) * 85}%` /* the number above the tallest still fits */ }}
                  >
                    {open ? (
                      <span className="w-full flex-1 rounded-t bg-primary/25" />
                    ) : (
                      <>
                        {week.answers > right && <span className="w-full rounded-t bg-muted-foreground/35" style={{ flexGrow: week.answers - right }} />}
                        {right > 0 && <span className={cn("w-full bg-primary", week.answers === right && "rounded-t")} style={{ flexGrow: right }} />}
                      </>
                    )}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
        <ol className="mt-2 flex gap-1.5 sm:gap-3" aria-hidden="true">
          {weeks.map((week) => (
            <li key={week.id} className="min-w-0 flex-1 truncate text-center text-[11px] text-muted-foreground">{week.right_answers === null ? "сега" : shortDate(week.start_date)}</li>
          ))}
        </ol>
      </div>

      <details className="mt-5 text-sm">
        <summary className="inline-flex min-h-11 cursor-pointer items-center rounded-lg font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">Покажете като таблица</summary>
        <div className="mt-2 overflow-x-auto rounded-xl border border-border/60">
          <table className="w-full text-left">
            <thead className="bg-muted/50 text-xs text-muted-foreground">
              <tr><th scope="col" className="px-3 py-2 font-semibold">Седмица</th><th scope="col" className="px-3 py-2 font-semibold">Въпрос</th><th scope="col" className="px-3 py-2 text-right font-semibold">Отговори</th><th scope="col" className="px-3 py-2 text-right font-semibold">Познали</th></tr>
            </thead>
            <tbody>
              {weeks.map((week) => (
                <tr key={week.id} className="border-t border-border/60">
                  <td className="whitespace-nowrap px-3 py-2">{shortDate(week.start_date)}</td>
                  <td className="px-3 py-2 [overflow-wrap:anywhere]">{week.title}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{count(week.answers)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{week.right_answers === null ? "още е отворен" : `${count(week.right_answers)} (${share(week.right_answers, week.answers)}%)`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  );
};

const Extreme = ({ kind, question }: { kind: "hardest" | "easiest"; question: Numbers }) => {
  const percent = share(question.right_answers, question.answers);
  const Icon = kind === "hardest" ? Mountain : Sprout;
  return (
    <Card className="flex flex-col gap-3">
      <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-muted-foreground">
        <Icon className="size-4 text-primary" aria-hidden="true" />{kind === "hardest" ? "Най-трудният въпрос" : "Най-лесният въпрос"}
      </p>
      <p className="line-clamp-2 font-bold leading-snug [overflow-wrap:anywhere]">{question.title}</p>
      <div className="mt-auto space-y-2">
        <Meter value={percent} label={`Познали: ${percent}%`} />
        <p className="text-sm text-muted-foreground"><span className="font-semibold text-foreground">{percent}%</span> познали · {count(question.right_answers)} от {count(question.answers)}</p>
      </div>
    </Card>
  );
};

const Me = ({ me }: { me: Statistics["me"] }) => {
  if (!me) {
    return (
      <Card className="flex flex-col gap-4 border-primary/20 bg-gradient-to-br from-primary/10 via-card to-card">
        <h3 className="text-lg font-bold">Вашите резултати</h3>
        <p className="text-sm leading-relaxed text-muted-foreground">Влезте, за да видите колко сте познали, на кое място сте и колко верни отговора имате подред.</p>
        <Button asChild className="self-start"><Link to={loginPath("/weekly-poll")}>Вход</Link></Button>
      </Card>
    );
  }
  const facts = [
    { label: "Познати", value: count(me.correct_answers), note: `от ${count(me.answers)}` },
    { label: "Място", value: me.place ? `${me.place}.` : "—", note: me.place ? `от ${count(me.of)}` : "" },
    { label: "Подред", value: count(me.streak), note: me.streak === 1 ? "верен" : "верни", flame: me.streak >= 2 },
  ];
  const mine = share(me.correct_answers, me.answers);
  return (
    <Card aria-labelledby="poll-me-title" className="flex flex-col gap-4 border-primary/20 bg-gradient-to-br from-primary/10 via-card to-card">
      <h3 id="poll-me-title" className="text-lg font-bold">Вашите резултати</h3>
      {me.answers === 0 ? (
        <p className="text-sm leading-relaxed text-muted-foreground">Още не сте отговаряли. Отговорете на въпроса на седмицата по-горе и ще видите мястото си тук.</p>
      ) : (
        <dl className="grid grid-cols-3 gap-2">
          {facts.map(({ label, value, note, flame }) => (
            <div key={label} className="min-w-0 rounded-xl border border-border/50 bg-background/70 p-3">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="mt-1">
                <span className="flex items-center gap-1 text-2xl font-black">{flame && <Flame className="size-5 shrink-0 text-amber-500" aria-hidden="true" />}{value}</span>
                {note && <span className="block text-xs text-muted-foreground">{note}</span>}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {me.answers > 0 && (
        <div className="space-y-2">
          <Meter value={mine} label={`Вашите познати: ${mine}%`} />
          <p className="text-sm text-muted-foreground"><span className="font-semibold text-foreground">{mine}%</span> от вашите отговори са верни</p>
        </div>
      )}
      {me.answers > 0 && me.streak >= 2 && <p className="text-sm text-muted-foreground">{rightAnswers(me.streak)} подред. Не спирайте!</p>}
      {!me.in_leaderboard && (
        <p className="text-sm leading-relaxed text-muted-foreground">
          Името ви не се показва в класацията.{" "}
          <Link to="/profile?tab=progress" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            Включете „Участвам публично“<ArrowRight className="size-3.5" aria-hidden="true" />
          </Link>
        </p>
      )}
    </Card>
  );
};

const PLACES = ["bg-amber-400 text-amber-950", "bg-slate-300 text-slate-900", "bg-orange-300 text-orange-950"];

const Leaderboard = ({ entries }: { entries: Statistics["leaderboard"] }) => {
  const { user } = useAuth();
  return (
    <Card aria-labelledby="poll-leaders-title">
      <h3 id="poll-leaders-title" className="flex items-center gap-2 text-lg font-bold"><Trophy className="size-5 text-primary" aria-hidden="true" />Класация</h3>
      <p className="mb-5 mt-1 text-sm text-muted-foreground">До 5 души с най-много верни отговора. В нея са само хората, включили „Участвам публично“ в профила си.</p>
      {entries.length ? (
        <ol className="space-y-2">
          {entries.map((entry, index) => {
            const mine = user?.username === entry.username;
            return (
              <li key={entry.id} className={cn("flex min-w-0 items-center gap-3 rounded-xl p-3", mine ? "bg-primary/10 ring-1 ring-primary/20" : "bg-muted/40")}>
                <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-black tabular-nums", PLACES[index] ?? "bg-background text-muted-foreground")} aria-label={`Място ${index + 1}`}>
                  {index < 3 ? <Medal className="size-4" aria-hidden="true" /> : index + 1}
                </span>
                <UserAvatar username={entry.username} avatarUrl={entry.avatar_url} siteRole={entry.site_role} className="hidden size-10 shrink-0 min-[360px]:flex" />
                <div className="min-w-0 flex-1">
                  {entry.public_profile ? (
                    <Link to={publicProfilePath(entry.username)} className="rounded font-semibold [overflow-wrap:anywhere] hover:text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{entry.username}</Link>
                  ) : (
                    <span className="font-semibold [overflow-wrap:anywhere]">{entry.username}</span>
                  )}
                  {mine && <span className="ml-2 text-xs text-primary">Вие</span>}
                  <SiteRoleBadge role={entry.site_role} compact className="ml-2" />
                </div>
                <span className="shrink-0 text-right font-bold tabular-nums text-primary">
                  {count(entry.correct_answers)}
                  <span className="block text-xs font-normal text-muted-foreground">от {count(entry.answers)}</span>
                </span>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="py-6 text-center text-sm text-muted-foreground">Още няма хора в класацията.</p>
      )}
    </Card>
  );
};

export const PollStatistics = () => {
  const { user } = useAuth();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["pollStatistics", user?.username ?? null], // „Вашите резултати“ are different for every person
    queryFn: getPollStatistics,
  });

  if (isLoading) {
    return <div role="status" aria-label="Зареждане на статистиката" className="mt-8 grid gap-4 sm:grid-cols-3">{[1, 2, 3].map((item) => <Skeleton key={item} className="h-36 rounded-2xl" />)}</div>;
  }

  if (isError || !data) {
    return (
      <div role="alert" className="mt-8 flex flex-col items-start gap-3 rounded-2xl border border-destructive/50 bg-destructive/10 p-6 text-destructive">
        <p className="flex gap-2"><AlertCircle className="size-5 shrink-0" aria-hidden="true" />{error?.message ?? "Статистиката не се зареди."}</p>
        <Button size="sm" variant="outline" onClick={() => void refetch()}>Опитайте отново</Button>
      </div>
    );
  }

  const percent = share(data.correct_answers, data.total_answers);
  // An answer kept from an older version of the site (the worker keeps the last ones for the time without internet).
  const weeks = data.weeks ?? [], leaderboard = data.leaderboard ?? [];
  return (
    <section aria-labelledby="poll-statistics-title" className="mt-8 space-y-4">
      <div className="mb-2">
        <h2 id="poll-statistics-title" className="text-2xl font-semibold">Статистика</h2>
        <p className="mt-1 text-sm text-muted-foreground">Общите числа на всички седмични въпроси.</p>
      </div>
      <div className="grid grid-cols-3 gap-2 sm:gap-4">
        <Tile label="Участници" value={count(data.total_participants)} icon={Users} note={data.total_participants === 1 ? "човек е отговарял" : "души са отговаряли"} />
        <Tile label="Изпратени отговори" value={count(data.total_answers)} icon={CircleHelp} note="на всички въпроси" />
        <Tile label="Познати" value={`${percent}%`} icon={CheckCircle2} note={`${rightAnswers(data.correct_answers)} от ${count(data.total_answers)}`}>
          <Meter value={percent} label={`Познати: ${percent}%`} />
        </Tile>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,21rem)]">
        {weeks.length > 0 ? <Weeks weeks={weeks} /> : <Card><p className="text-sm text-muted-foreground">Още няма въпроси за показване.</p></Card>}
        <Me me={data.me ?? null} />
      </div>
      {(data.hardest || data.easiest) && (
        <div className="grid gap-4 sm:grid-cols-2">
          {data.hardest && <Extreme kind="hardest" question={data.hardest} />}
          {data.easiest && <Extreme kind="easiest" question={data.easiest} />}
        </div>
      )}
      <Leaderboard entries={leaderboard} />
    </section>
  );
};
