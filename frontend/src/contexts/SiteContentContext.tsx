import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";

import { SiteContentContext } from "@/contexts/site-content-context";
import { useSettings } from "@/hooks/use-settings";
import { getSiteContent, type SiteContentChanges } from "@/lib/api";
import { usePreviewMessage } from "@/lib/preview-frame";
import { mergeContent, SITE_DOCUMENTS } from "@/lib/site-content";

const CACHE_KEY = "pgknma-site-content-v1";
const NOTHING: SiteContentChanges = { version: "", changes: {} };

const parse = (text: string | null | undefined): SiteContentChanges | null => {
  try {
    const found = JSON.parse(text ?? "") as SiteContentChanges;
    return typeof found?.version === "string" && found.changes ? found : null;
  } catch {
    return null;
  }
};

/** Django puts the changes in the page itself, so the first thing on the screen is already right. */
const fromPage = () => parse(document.getElementById("site-content")?.textContent);
const fromLastVisit = () => {
  try { return parse(localStorage.getItem(CACHE_KEY)); } catch { return null; }
};

/** Without internet the page is a saved copy and can be older than what this browser already knows. */
const newer = (one: SiteContentChanges | null, other: SiteContentChanges | null) => (
  (parseFloat(other?.version ?? "") || 0) > (parseFloat(one?.version ?? "") || 0) ? other! : one ?? other ?? NOTHING
);

export const SiteContentProvider = ({ children }: { children: ReactNode }) => {
  const { settings } = useSettings();
  const [current, setCurrent] = useState(() => newer(fromPage(), fromLastVisit()));
  const shown = usePreviewMessage("content");

  const refresh = useCallback(async () => {
    setCurrent(await getSiteContent());
  }, []);

  // The status of the site is asked for every half a minute and says when something was changed.
  const latest = settings?.content_version;
  const { data: found } = useQuery({
    queryKey: ["siteContent", latest], queryFn: getSiteContent, enabled: latest !== undefined && latest !== current.version, staleTime: Infinity,
  });
  useEffect(() => { if (found) setCurrent(found); }, [found]);

  useEffect(() => {
    try { localStorage.setItem(CACHE_KEY, JSON.stringify(current)); } catch { /* only for the next visit */ }
  }, [current]);

  const value = useMemo(() => ({
    // Next to a form of the admin one of the documents is the one that is being written.
    content: mergeContent(Object.fromEntries(SITE_DOCUMENTS.map((name) => [name, shown?.name === name ? shown.data : current.changes[name]])), current.hidden),
    around: current.around ?? [],
    version: current.version,
    refresh,
  }), [current, refresh, shown]);

  return <SiteContentContext.Provider value={value}>{children}</SiteContentContext.Provider>;
};
