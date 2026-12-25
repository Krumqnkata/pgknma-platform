import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router-dom";

import { InteriorPage, InteriorPageHero, InteriorSection } from "@/components/InteriorPage";
import { PageBlocks } from "@/components/pages/PageBlocks";
import { Pencil } from "@/components/pencil/Pencil";
import { ContentSkeleton, QueryErrorState } from "@/components/query/QueryStates";
import { useSEO } from "@/hooks/use-seo";
import { getSitePage, type SitePage as Page } from "@/lib/api";
import NotFound from "@/pages/NotFound";

export const SitePageView = ({ page, preview = false }: { page: Page; preview?: boolean }) => {
  useSEO({ title: page.title, description: page.text || undefined, ogImage: page.picture || undefined });
  const target = `page:${page.id}`;

  return (
    <InteriorPage>
      <InteriorPageHero
        art={page.art}
        eyebrow={page.label && <Pencil target={target} path={["label"]} text={page.label}>{page.label}</Pencil>}
        title={<Pencil target={target} path={["title"]} text={page.title}>{page.title}</Pencil>}
        description={page.text && <Pencil target={target} path={["text"]} text={page.text} long>{page.text}</Pencil>}
      />
      <InteriorSection containerClassName="max-w-5xl"><PageBlocks page={page} preview={preview} /></InteriorSection>
    </InteriorPage>
  );
};

/** A page made in „Страници“ in the admin. Every other unknown address is „Тази страница отсъства“. */
const SitePage = () => {
  const { slug = "" } = useParams<{ slug: string }>();
  const { data: page, isPending, error, refetch } = useQuery({ queryKey: ["page", slug], queryFn: () => getSitePage(slug), staleTime: 60_000 });

  if (page && page.path !== `/${slug}`) return <Navigate to={page.path} replace />; // its address was changed
  if (page) return <SitePageView page={page} />;
  if (page === null) return <NotFound />;
  return (
    <InteriorPage>
      <InteriorSection containerClassName="max-w-4xl">
        {isPending ? <ContentSkeleton variant="detail" label="Зареждане на страницата" /> : <QueryErrorState message={error?.message} onRetry={() => void refetch()} />}
      </InteriorSection>
    </InteriorPage>
  );
};

export default SitePage;
