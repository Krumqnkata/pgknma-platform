import { useEffect, useState } from "react";
import { BellRing, Megaphone, PartyPopper, TriangleAlert, X, type LucideIcon } from "lucide-react";

import { SiteText } from "@/components/pencil/SiteText";
import { SiteLink } from "@/components/SiteLink";
import { useSiteContent } from "@/hooks/use-site-content";
import { isPreviewFrame } from "@/lib/preview-frame";
import type { NoticeTone } from "@/lib/site-content";
import { cn } from "@/lib/utils";

const CLOSED_KEY = "pgknma-closed-notice";

const TONES: Record<NoticeTone, { icon: LucideIcon; look: string }> = {
  info: { icon: Megaphone, look: "bg-cyan-900 text-white" },
  good: { icon: PartyPopper, look: "bg-emerald-800 text-white" },
  warn: { icon: TriangleAlert, look: "bg-amber-300 text-amber-950" },
  urgent: { icon: BellRing, look: "bg-red-700 text-white" },
};

const lastClosed = () => {
  try { return localStorage.getItem(CLOSED_KEY); } catch { return null; }
};

/** „Съобщение най-горе“ from the admin. It goes away on its day, or when the visitor closes it. */
const SiteNotice = () => {
  const { notice } = useSiteContent();
  const [closed, setClosed] = useState(lastClosed);
  const [now, setNow] = useState(() => Date.now());
  const until = notice.until ? new Date(notice.until).getTime() : Infinity;

  useEffect(() => {
    if (!Number.isFinite(until) || until <= Date.now()) return undefined;
    // A page can stay open for days, so it looks again from time to time.
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, [until]);

  const hidden = !notice.visible || !notice.text || until <= now || closed === notice.text;
  if (hidden && !(isPreviewFrame && notice.text)) return null;

  const { icon: Icon, look } = TONES[notice.tone] ?? TONES.info;
  const close = () => {
    setClosed(notice.text);
    try { localStorage.setItem(CLOSED_KEY, notice.text); } catch { /* closed only for this page */ }
  };

  return (
    <div role={notice.tone === "urgent" ? "alert" : "region"} aria-label="Съобщение" className={cn("relative z-30 print:hidden", look, hidden && "opacity-60")}>
      <div className="container mx-auto flex items-center gap-3 px-4 py-2.5">
        <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
        <p className="min-w-0 flex-1 text-sm font-semibold leading-snug [overflow-wrap:anywhere] sm:text-base">
          <SiteText doc="notice" at="text" />
          {notice.link && (
            <SiteLink to={notice.link} className="-my-2 ml-2 inline-block py-2 font-bold underline underline-offset-4 hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-current">
              {notice.button || "Вижте повече"}
            </SiteLink>
          )}
        </p>
        <button type="button" onClick={close} aria-label="Затворете съобщението" className="-mr-2 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-black/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-current">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};

export default SiteNotice;
