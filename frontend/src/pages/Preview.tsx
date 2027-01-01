import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, EyeOff, Loader2 } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { InteriorPage, InteriorSection } from "@/components/InteriorPage";
import NewsCard from "@/components/news/NewsCard";
import RecordPreview from "@/components/preview/RecordPreview";
import { ContentSkeleton, QueryEmptyState, QueryErrorState } from "@/components/query/QueryStates";
import RulesContent from "@/components/RulesContent";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/use-toast";
import { approvePreview, getPreview, type Post, type PostCard, type SitePage } from "@/lib/api";
import { formatSiteDate } from "@/lib/date-time";
import { usePreviewMessage } from "@/lib/preview-frame";
import { AssistantExamples, AssistantGreeting } from "@/components/AIAssistant";
import { SiteText } from "@/components/pencil/SiteText";
import { useSiteContent } from "@/hooks/use-site-content";
import type { JokeKind } from "@/lib/site-content";
import FeatureDisabledPage from "@/pages/FeatureDisabledPage";
import MaintenancePage from "@/pages/MaintenancePage";
import { PostView } from "@/pages/Post";
import { SitePageView } from "@/pages/SitePage";

/** What is being written in the admin right now, in the frame next to the form. */
const Draft = () => {
  const post = usePreviewMessage("post");
  const page = usePreviewMessage("page");
  const record = usePreviewMessage("record");
  if (record) return <RecordPreview type={record.type} record={record.record} />;
  if (page) return <SitePageView page={page.page as unknown as SitePage} preview />;
  if (!post) return <InteriorPage><InteriorSection containerClassName="max-w-4xl"><ContentSkeleton variant="detail" label="Зареждане на прегледа" /></InteriorSection></InteriorPage>;
  if (post.view === "card") {
    return <InteriorPage><InteriorSection containerClassName="max-w-md"><NewsCard article={post.post as unknown as PostCard} /></InteriorSection></InteriorPage>;
  }
  return <PostView post={post.post as unknown as Post} preview />;
};

/** Approved, published, and its day has come. */
const isOut = (post?: Post) => Boolean(post?.published && post.allowed && (!post.published_at || new Date(post.published_at) <= new Date()));

/** A draft on its secret address: „/preview/<ключ>“ from „Таен линк“ in the admin. */
const Shared = ({ secret }: { secret: string }) => {
  const queryClient = useQueryClient();
  const [approving, setApproving] = useState(false);
  const { data, isPending, error, refetch } = useQuery({ queryKey: ["preview", secret], queryFn: () => getPreview(secret), staleTime: 0, retry: 1 });

  if (!data) {
    return (
      <InteriorPage>
        <InteriorSection containerClassName="max-w-3xl">
          {isPending ? <ContentSkeleton variant="detail" label="Зареждане на прегледа" />
            : data === null ? <QueryEmptyState art="lock" title="Линкът вече не работи" description="Изтекъл е или е спрян. Поискайте нов от човека, който ви го е пратил." />
              : <QueryErrorState message={error?.message} onRetry={() => void refetch()} />}
        </InteriorSection>
      </InteriorPage>
    );
  }

  const approve = async () => {
    setApproving(true);
    try {
      const after = await approvePreview(secret, data.version);
      queryClient.setQueryData(["preview", secret], after);
      const { post } = after ?? {};
      toast({
        title: "Одобрена",
        description: isOut(post) ? "Вече е на сайта." : post?.published && post.published_at ? `Излиза на сайта на ${formatSiteDate(post.published_at)}` : "Публикацията излиза на сайта, щом авторът ѝ я пусне.",
      });
    } catch (problem) {
      toast({ title: "Не стана", description: problem instanceof Error ? problem.message : undefined, variant: "destructive" });
    } finally {
      setApproving(false);
    }
  };
  const isPublic = isOut(data.post) && !data.change;

  return (
    <>
      <div role="note" className="border-b border-amber-500/40 bg-amber-100 text-amber-950">
        <div className="container mx-auto flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
          <EyeOff className="h-5 w-5 shrink-0" aria-hidden="true" />
          <p className="min-w-0 flex-1 basis-60 text-sm">
            <strong>{data.change ? "Така ще изглежда с промяната. На сайта още е старата версия." : isPublic ? "Това вече е на сайта." : "Това е чернова и още не е на сайта."}</strong> Пратена от {data.sent_by}. Линкът работи до {formatSiteDate(data.expires_at)}
          </p>
          {data.approved && !isPublic && <span className="inline-flex items-center gap-1.5 text-sm font-bold"><BadgeCheck className="h-5 w-5" aria-hidden="true" />Одобрена</span>}
          {isPublic && data.post && <Button asChild size="sm" className="bg-amber-950 text-white hover:bg-amber-900"><Link to={`/post/${data.post.id}`}>Вижте я на сайта</Link></Button>}
          {data.can_approve && (
            <Button type="button" size="sm" disabled={approving} onClick={approve} className="bg-emerald-700 text-white hover:bg-emerald-800">
              {approving ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <BadgeCheck className="h-4 w-4" aria-hidden="true" />}Одобри
            </Button>
          )}
        </div>
      </div>
      {data.post ? <PostView post={data.post} preview /> : data.page ? <SitePageView page={data.page} preview /> : null}
    </>
  );
};

const AssistantPreview = () => (
  <InteriorPage>
    <InteriorSection containerClassName="max-w-md">
      <p className="mb-6 w-fit max-w-[15rem] rounded-2xl rounded-bl-md border border-primary/25 bg-card px-3 py-2.5 text-sm shadow-xl"><span className="font-semibold">Здравейте! 👋</span> <SiteText doc="assistant" at="bubble" /></p>
      <div className="rounded-3xl border border-border bg-card p-5 shadow-sm"><AssistantGreeting /><AssistantExamples onChoose={() => undefined} /></div>
    </InteriorSection>
  </InteriorPage>
);

const JOKES: [JokeKind, string][] = [
  ["not_found", "Страницата липсва"], ["errors", "Нещо не се зареди"], ["game_won", "Спечелена игра"], ["game_lost", "Загубена игра"],
  ["game_expired", "Времето изтече"], ["poll_right", "Верен отговор в анкетата"], ["poll_wrong", "Грешен отговор в анкетата"],
];

const JokesPreview = () => {
  const { jokes } = useSiteContent();
  return (
    <InteriorPage>
      <InteriorSection containerClassName="max-w-3xl">
        <div className="space-y-6">
          {JOKES.map(([kind, name]) => (
            <section key={kind} className="rounded-3xl border border-border bg-card p-6 shadow-sm">
              <h2 className="mb-3 text-lg font-black">{name}</h2>
              <ul className="list-disc space-y-1.5 pl-5">{jokes[kind].map((joke) => <li key={joke}>{joke}</li>)}</ul>
            </section>
          ))}
        </div>
      </InteriorSection>
    </InteriorPage>
  );
};

const RobotsPreview = () => {
  const { robots } = useSiteContent();
  return (
    <InteriorPage>
      <InteriorSection containerClassName="max-w-4xl">
        <pre tabIndex={0} aria-label="robots.txt" className="overflow-x-auto rounded-2xl border border-border bg-card p-5 text-xs leading-relaxed">{robots.text}</pre>
      </InteriorSection>
    </InteriorPage>
  );
};

const Preview = () => {
  const { key = "" } = useParams<{ key: string }>();
  if (key === "draft") return <Draft />;
  // The rules are in the profile, behind the sign-in; their form in the admin shows them here.
  if (key === "rules") return <InteriorPage><InteriorSection containerClassName="max-w-4xl"><RulesContent /></InteriorSection></InteriorPage>;
  // The same for what is seen only at a special moment.
  if (key === "maintenance") return <><MaintenancePage /><FeatureDisabledPage /></>;
  if (key === "assistant") return <AssistantPreview />;
  if (key === "jokes") return <JokesPreview />;
  if (key === "robots") return <RobotsPreview />;
  return <Shared secret={key} />;
};

export default Preview;
