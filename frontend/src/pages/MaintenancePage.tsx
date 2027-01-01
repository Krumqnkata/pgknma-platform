import { useEffect } from "react";
import { RotateCw } from "lucide-react";

import logoDark from "/logo-dark.png";
import { SiteArt } from "@/components/art/SiteArt";
import { Button } from "@/components/ui/button";
import { useSiteContent } from "@/hooks/use-site-content";
import { formatSiteDateTime } from "@/lib/date-time";
import { isPreviewFrame } from "@/lib/preview-frame";

/** Its texts are in „Поддръжка и спрени части“ in the admin; without the server they are the ones in the file. */
const MaintenancePage = () => {
  const { closed } = useSiteContent();
  const until = closed.until && (isPreviewFrame || Date.parse(closed.until) > Date.now()) ? closed.until : "";

  useEffect(() => {
    const root = document.documentElement;
    if (root.classList.contains("dark")) return undefined;
    root.classList.add("dark");
    return () => root.classList.remove("dark");
  }, []);

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-background p-4 text-foreground">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_15%_10%,hsl(var(--primary)/0.18),transparent_34%),radial-gradient(circle_at_90%_80%,hsl(210_100%_55%/0.10),transparent_36%)]" aria-hidden="true" />
      <div className="relative max-w-2xl rounded-3xl border border-border/70 bg-card/90 p-7 text-center shadow-2xl backdrop-blur-xl sm:p-12">
        <img src={logoDark} className="mx-auto mb-6 h-auto w-24" alt="ПГКНМА" />
        <SiteArt name="cone" className="art-wiggle mx-auto mb-5 block h-20 w-20" />
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-primary">{closed.label}</p>
        <h1 className="mt-2 text-balance text-3xl font-black tracking-tight sm:text-5xl">{closed.title}</h1>
        <p className="mt-4 whitespace-pre-line text-base leading-relaxed text-muted-foreground">{closed.text}</p>
        {until && (
          <p className="mx-auto mt-5 w-fit rounded-2xl bg-primary/10 px-5 py-3 font-semibold">
            Очакваме да сме готови на <time dateTime={until}>{formatSiteDateTime(until, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}</time>
          </p>
        )}
        <Button onClick={() => window.location.reload()} className="mt-7"><RotateCw className="h-4 w-4" aria-hidden="true" />Опитайте отново</Button>
        {closed.thanks && <p className="mt-7 text-sm text-muted-foreground">{closed.thanks}</p>}
      </div>
    </div>
  );
};

export default MaintenancePage;
