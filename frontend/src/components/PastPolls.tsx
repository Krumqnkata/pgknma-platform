import { useEffect, useRef } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Check, Lightbulb, X } from "lucide-react";

import { ContentSkeleton } from "@/components/query/QueryStates";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { getPastPolls, type PastPoll } from "@/lib/api";
import { formatSiteDate } from "@/lib/date-time";
import hljs from "@/lib/syntax-highlighter";
import { cn } from "@/lib/utils";

/** The text of a question, shown as code exactly as it was typed. */
export const PollCode = ({ text }: { text: string }) => {
  const place = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!place.current) return;
    delete place.current.dataset.highlighted; // another text in the same place
    place.current.textContent = text;
    hljs.highlightElement(place.current);
  }, [text]);
  return <pre className="whitespace-pre-wrap break-words text-sm"><code ref={place} className="language-python" /></pre>;
};

/** Why the right answer is right. */
export const PollWhy = ({ text }: { text: string }) => (
  <div className="flex gap-3 rounded-2xl border border-primary/25 bg-primary/5 px-4 py-3">
    <Lightbulb className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
    <p className="whitespace-pre-line text-sm leading-relaxed [overflow-wrap:anywhere]"><strong className="block">Защо това е верният отговор</strong>{text}</p>
  </div>
);

const Question = ({ poll }: { poll: PastPoll }) => (
  <AccordionItem value={String(poll.id)} className="rounded-2xl border border-border/60 bg-card/80 px-4 shadow-sm sm:px-5">
    <AccordionTrigger className="gap-3 py-4 text-left hover:no-underline">
      <span className="min-w-0 flex-1">
        <span className="block font-bold leading-snug [overflow-wrap:anywhere]">{poll.title}</span>
        <span className="mt-1 block text-xs font-normal text-muted-foreground">
          До {formatSiteDate(poll.end_date, { day: "numeric", month: "long", year: "numeric" })}{poll.answers > 0 && ` · познали ${poll.right_answers} от ${poll.answers}`}
        </span>
      </span>
      {poll.selected && (
        <span className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full", poll.selected === poll.correct ? "bg-emerald-600 text-white" : "bg-muted text-muted-foreground")}>
          {poll.selected === poll.correct ? <Check className="h-4 w-4" aria-hidden="true" /> : <X className="h-4 w-4" aria-hidden="true" />}
          <span className="sr-only">{poll.selected === poll.correct ? "Познахте" : "Не познахте"}</span>
        </span>
      )}
    </AccordionTrigger>
    <AccordionContent className="space-y-4 pb-5">
      {poll.image_url && <img src={poll.image_url} alt="" loading="lazy" className="max-h-80 w-full rounded-xl object-contain" />}
      {poll.task_description && <div className="rounded-xl border border-border/60 bg-muted/35 p-4"><PollCode text={poll.task_description} /></div>}
      <ul className="grid gap-2">
        {poll.options.map((option) => {
          const isRight = option.key === poll.correct, isMine = option.key === poll.selected;
          return (
            <li key={option.id} className={cn("flex items-start gap-3 rounded-xl border px-4 py-3 text-sm", isRight ? "border-emerald-500/50 bg-emerald-500/10 font-semibold" : "border-border/60")}>
              <span className="uppercase text-muted-foreground" aria-hidden="true">{option.key}</span>
              <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{option.text}{option.image_url && <img src={option.image_url} alt="" loading="lazy" className="mt-2 max-h-40 rounded-md object-contain" />}</span>
              {(isRight || isMine) && <span className="shrink-0 text-xs text-muted-foreground">{isRight ? isMine ? "Верен, вашият" : "Верен" : "Вашият"}</span>}
            </li>
          );
        })}
      </ul>
      {poll.explanation && <PollWhy text={poll.explanation} />}
    </AccordionContent>
  </AccordionItem>
);

/** „Минали въпроси“: everybody can see what was asked, what was right and why. */
export const PastPolls = () => {
  const { user } = useAuth();
  const { data, isLoading, isError, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ["pastPolls", user?.id ?? null], queryFn: ({ pageParam }) => getPastPolls(pageParam), initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.has_more ? pages.length + 1 : undefined), staleTime: 5 * 60 * 1000,
  });
  const polls = data?.pages.flatMap((page) => page.results) ?? [];
  if (isLoading) return <ContentSkeleton variant="list" count={3} label="Зареждане на миналите въпроси" />;
  if (isError || !polls.length) return null; // the question of the week does not wait for them
  return (
    <section aria-labelledby="past-polls" className="mx-auto max-w-3xl">
      <h2 id="past-polls" className="mb-4 text-2xl font-black tracking-tight">Минали въпроси</h2>
      <Accordion type="single" collapsible className="space-y-3">
        {polls.map((poll) => <Question key={poll.id} poll={poll} />)}
      </Accordion>
      {hasNextPage && <div className="mt-5 text-center"><Button variant="outline" onClick={() => void fetchNextPage()} disabled={isFetchingNextPage}>{isFetchingNextPage ? "Зареждам…" : "Покажете още"}</Button></div>}
    </section>
  );
};
