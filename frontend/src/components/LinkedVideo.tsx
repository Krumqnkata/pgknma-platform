import { type CSSProperties } from "react";
import { ExternalLink } from "lucide-react";

import { ExternalContentAsk } from "@/components/ExternalContent";
import { useExternalContent } from "@/hooks/use-external-content";
import { videoFrom } from "@/lib/video-links";
import { cn } from "@/lib/utils";

/** A video from YouTube, Instagram, Facebook or TikTok, by its ordinary address. */
export const LinkedVideo = ({ url, text }: { url: string; text?: string }) => {
  const video = videoFrom(url);
  const { open, show } = useExternalContent();
  if (!video) return <p className="my-4"><a className="text-primary underline underline-offset-4" href={url} target="_blank" rel="noopener noreferrer">{text || url}</a></p>;

  const upright = !video.ratio || video.ratio > 100;
  const size: CSSProperties = open ? (video.ratio ? { aspectRatio: `100 / ${video.ratio}` } : { height: video.height }) : {};
  const title = text || `Видео от ${video.name}`;

  return (
    <figure className="not-prose my-6">
      <div className={cn("mx-auto w-full overflow-hidden rounded-2xl border border-border bg-muted print:hidden", open && upright && (video.ratio ? "max-w-[21rem]" : "max-w-[30rem]"))} style={size}>
        {open ? (
          <iframe
            src={video.embed}
            title={title}
            loading="lazy"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; fullscreen; gyroscope; picture-in-picture; web-share"
            allowFullScreen
            referrerPolicy="strict-origin-when-cross-origin"
            className="h-full w-full border-0"
          />
        ) : (
          <ExternalContentAsk site={video.name} action={`Покажете видеото от ${video.name}`} onShow={show} className="py-9" />
        )}
      </div>
      <figcaption className="mt-2 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center text-sm text-muted-foreground">
        {text && <span>{text}</span>}
        <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline">Отворете в {video.name}<ExternalLink className="h-3.5 w-3.5" aria-hidden="true" /></a>
      </figcaption>
    </figure>
  );
};
