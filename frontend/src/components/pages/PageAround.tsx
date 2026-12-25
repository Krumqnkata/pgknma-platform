import { lazy, Suspense, useContext, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";

import { InteriorSection } from "@/components/InteriorPage";
import { SiteContentContext } from "@/contexts/site-content-context";
import { getSitePage, pageSlug, type SitePage } from "@/lib/api";
import { usePreviewMessage } from "@/lib/preview-frame";

// Few pages have such blocks, so the others do not wait for their code.
const PageBlocks = lazy(() => import("@/components/pages/PageBlocks").then((module) => ({ default: module.PageBlocks })));

const written = <T,>(id: string): T | null => {
  try { return JSON.parse(document.getElementById(id)?.textContent ?? "") as T; } catch { return null; }
};

/** Django puts the blocks of the opened page in it, so they do not push it down a moment later. */
const fromServer = (path: string, version: string) => {
  const page = written<SitePage>("site-around");
  return page?.path === path && written<{ version: string }>("site-content")?.version === version ? page : undefined;
};

/** „Твои блокове“ from the form of a page of the site („Новини“, „Контакти“): above it and below it. */
export const PageAround = ({ children }: { children: ReactNode }) => {
  const { pathname } = useLocation();
  const path = pathname.replace(/\/+$/, "") || "/";
  const { around, version } = useContext(SiteContentContext);
  const { data } = useQuery({
    queryKey: ["page-around", path, version], queryFn: () => getSitePage(pageSlug(path)), enabled: around.includes(path),
    initialData: () => fromServer(path, version), staleTime: Infinity,
    placeholderData: (before) => (before?.path === path ? before : undefined), // while a change is coming
  });
  const draft = usePreviewMessage("around");
  const page = draft ? draft.page as unknown as SitePage : around.includes(path) ? data : null;
  const place = page ? page.blocks.findIndex(({ type }) => type === "itself") : -1;
  if (!page || place < 0) return <>{children}</>;

  const part = (label: string, from: number, to: number) => from < to && (
    <aside aria-label={label}>
      <InteriorSection containerClassName="max-w-5xl">
        <Suspense fallback={null}><PageBlocks page={page} preview={Boolean(draft)} from={from} to={to} /></Suspense>
      </InteriorSection>
    </aside>
  );
  return <>{part("Преди страницата", 0, place)}{children}{part("Още към страницата", place + 1, page.blocks.length)}</>;
};
