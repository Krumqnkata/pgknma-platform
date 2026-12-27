import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { PastPolls } from "@/components/PastPolls";
import PollCard, { PollRules } from "@/components/PollCard";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { toast } from "@/components/ui/use-toast";
import { getWeeklyPollStatus, submitWeeklyPollAnswer } from "@/lib/api";
import { useAuth } from "@/hooks/use-auth";
import { useGoToLogin } from "@/hooks/use-go-to-login";
import { ContentSkeleton, QueryEmptyState, QueryErrorState } from "@/components/query/QueryStates";
import { PollStatistics } from "@/components/PollStatistics";
import { InteriorPage, PageHero, InteriorSection } from '@/components/InteriorPage';
import { formatSiteDateTime } from '@/lib/date-time';
import { useSiteContent } from '@/hooks/use-site-content';
import { pickRandom } from '@/lib/playful-messages';
import { SiteArt } from '@/components/art/SiteArt';
import { ConfettiBurst } from '@/components/art/ConfettiBurst';

type AnswerKey = "a" | "b" | "c" | "d";

interface AnswerMoment {
  correct: boolean;
  correctKey: string;
  line: string;
}

/** What a guest has chosen, until they have signed in. */
const CHOICE_KEY = "pgknma-poll-choice";
const keptChoice = () => {
  try {
    return Number(sessionStorage.getItem(CHOICE_KEY)) || null;
  } catch {
    return null;
  }
};

const WeeklyPollContent = () => {
  const { isAuthenticated, user } = useAuth();
  const goToLogin = useGoToLogin();
  const [selectedOptionId, setSelectedOptionId] = useState<number | null>(keptChoice);
  // Only right after answering; a revisit shows the locked notice and the marked options instead.
  const [answerMoment, setAnswerMoment] = useState<AnswerMoment | null>(null);
  const { jokes } = useSiteContent();
  const queryClient = useQueryClient();

  const { data: pollStatus, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["weeklyPollStatus", user?.id ?? null],
    queryFn: getWeeklyPollStatus,
    staleTime: Infinity,
  });

  const { mutate: submitAnswer, isPending: isSubmitting } = useMutation({
    mutationFn: ({ questionId, optionId }: { questionId: number, optionId: number }) =>
      submitWeeklyPollAnswer(questionId, optionId),
    onSuccess: (data) => {
      queryClient.setQueryData(["weeklyPollStatus", user?.id ?? null], data);
      void queryClient.invalidateQueries({ queryKey: ["pollStatistics"] });
      const result = data.last_result;
      if (!result) return;
      const correct = result.selected === result.correct;
      setAnswerMoment({
        correct,
        correctKey: result.correct?.toUpperCase() ?? "",
        line: pickRandom(correct ? jokes.poll_right : jokes.poll_wrong),
      });
    },
    onError: (err) => {
      toast({
        title: "Грешка при изпращане",
        description: err.message || "Възникна грешка при записа на вашия отговор.",
        variant: "destructive",
      });
    },
  });

  const handleSubmit = useCallback(() => {
    if (!selectedOptionId || !pollStatus?.question?.id) {
      toast({ title: "Още няма избран отговор", description: "Маркирай един от вариантите и изпрати пак." });
      return;
    }
    if (!isAuthenticated) {
      try {
        sessionStorage.setItem(CHOICE_KEY, String(selectedOptionId));
      } catch { /* they choose again */ }
      goToLogin();
      return;
    }
    submitAnswer({ questionId: pollStatus.question.id, optionId: selectedOptionId });
  }, [goToLogin, isAuthenticated, selectedOptionId, pollStatus?.question?.id, submitAnswer]);

  useEffect(() => {
    if (!isAuthenticated) return;
    try {
      sessionStorage.removeItem(CHOICE_KEY);
    } catch { /* nothing was kept */ }
  }, [isAuthenticated]);

  const currentQuestion = pollStatus?.question;
  const isLocked = pollStatus?.is_locked ?? false;
  const lastResult = pollStatus?.last_result;

  const unlockLabel = useMemo(() => {
    if (!pollStatus?.unlocks_at) return null;
    return formatSiteDateTime(pollStatus.unlocks_at, {
      day: "numeric",
      month: "long",
      hour: "2-digit",
      minute: "2-digit",
    });
  }, [pollStatus?.unlocks_at]);

  if (isLoading) {
    return <ContentSkeleton variant="detail" label="Зареждане на седмичната анкета" />;
  }

  if (isError) {
    return (
      <QueryErrorState message={error.message} onRetry={() => void refetch()} />
    );
  }

  if (!currentQuestion) {
     return <QueryEmptyState art="poll" title="Няма активна анкета" description="Следващият въпрос ще се появи тук, когато бъде публикуван." />;
  }

  return (
    <PollCard
      question={currentQuestion}
      lastResult={lastResult}
      isLocked={isLocked}
      isSubmitting={isSubmitting}
      selected={currentQuestion.options.find((option) => (lastResult ? option.key === lastResult.selected : option.id === selectedOptionId))?.id ?? null}
      submitLabel={isAuthenticated ? undefined : "Влез, за да отговориш"}
      onSelect={setSelectedOptionId}
      onSubmit={handleSubmit}
      action={(
        <Button variant="outline" onClick={() => refetch()} className="shrink-0" disabled={isSubmitting || isLoading}>
          Опресни
        </Button>
      )}
    >
      {answerMoment && (
        <div
          role="status"
          className={`relative overflow-hidden rounded-2xl border px-5 py-6 text-center ${answerMoment.correct ? "border-emerald-400/60 bg-emerald-500/10" : "border-amber-400/60 bg-amber-500/10"}`}
        >
          {answerMoment.correct && <ConfettiBurst />}
          <SiteArt name={answerMoment.correct ? "trophy" : "pencil"} className="art-pop relative mx-auto block h-16 w-16" />
          <p className="relative mt-3 text-xl font-black">
            {answerMoment.correct ? "Браво, верен отговор!" : `Почти! Верен е вариант ${answerMoment.correctKey}.`}
          </p>
          <p className="relative mt-1 text-sm text-muted-foreground">{answerMoment.line}</p>
        </div>
      )}

      {isLocked ? (
        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <Badge variant="secondary" className="bg-amber-200 text-amber-900">Заключено</Badge>
          <div className="space-y-1">
            <p className="font-semibold">Вече сте отговорили на тази анкета.</p>
            {unlockLabel && <p className="text-xs text-amber-800">Периодът на анкетата приключва на {unlockLabel}.</p>}
          </div>
        </div>
      ) : <PollRules />}
    </PollCard>
  );
};

const WeeklyPoll = () => {
    const { isLoading } = useAuth();

    return (
      <InteriorPage>
        <PageHero path="/weekly-poll" art="poll" />
        <InteriorSection>
          {isLoading ? <ContentSkeleton variant="detail" label="Проверка на потребителската сесия" /> : <WeeklyPollContent />}

          <div className="mt-12">
            <PastPolls />
          </div>
          <div className="mt-10">
            <PollStatistics />
          </div>
        </InteriorSection>
      </InteriorPage>
    );
  };
  
  export default WeeklyPoll;
