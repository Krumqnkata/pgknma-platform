import { type ReactNode } from "react";
import { Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useExternalContent } from "@/hooks/use-external-content";
import { openCookieWindow } from "@/lib/cookie-consent";
import { cn } from "@/lib/utils";

/** Stands in the place of a frame from another site until the visitor asks for it. */
export const ExternalContentAsk = ({ site, action, onShow, className }: {
  site: string;
  action: string;
  onShow: () => void;
  className?: string;
}) => (
  <div className={cn("not-prose flex w-full font-sans flex-col items-center justify-center gap-2 bg-muted px-4 py-6 text-center print:hidden", className)}>
    <Button type="button" onClick={onShow} className="h-auto min-h-11 whitespace-normal rounded-full px-5 font-bold">
      <Play className="h-4 w-4 shrink-0 fill-current" aria-hidden="true" />{action}
    </Button>
    <p className="max-w-md text-xs leading-relaxed text-muted-foreground">Идва от {site}. Този сайт ще види IP адреса ви и може да запази свои бисквитки.</p>
    <button type="button" onClick={openCookieWindow} className="min-h-8 rounded text-xs font-semibold text-primary underline underline-offset-4 hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      Винаги показвай
    </button>
  </div>
);

/** A frame from another site. Every such frame goes through here or through `useExternalContent`. */
export const ExternalContent = ({ site, action, className, children }: {
  site: string;
  action: string;
  className?: string;
  children: ReactNode;
}) => {
  const { open, show } = useExternalContent();
  return open ? <>{children}</> : <ExternalContentAsk site={site} action={action} onShow={show} className={className} />;
};
