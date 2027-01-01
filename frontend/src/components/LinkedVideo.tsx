import { useState, type CSSProperties } from "react";
import { ExternalLink, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { videoFrom } from "@/lib/video-links";
import { cn } from "@/lib/utils";

/** A video from YouTube, Instagram, Facebook or TikTok, by its ordinary address. */
export const LinkedVideo = ({ url, text }: { url: string; text?: string }) => {
  const video = videoFrom(url);
  // YouTube keeps nothing in the browser until it is played. The others would, so they wait to be asked for.
  const [open, setOpen] = useState(video?.service === "youtube");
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
          <div className="flex flex-col items-center gap-3 px-5 py-9 text-center">
            <Button type="button" size="lg" onClick={() => setOpen(true)} className="h-auto min-h-12 whitespace-normal rounded-full px-6 font-bold">
              <Play className="h-5 w-5 fill-current" aria-hidden="true" />Покажете видеото от {video.name}
            </Button>
            <p className="max-w-md text-sm leading-relaxed text-muted-foreground">Идва от {video.name}, който може да запази свои бисквитки на устройството ви.</p>
          </div>
        )}
      </div>
      <figcaption className="mt-2 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center text-sm text-muted-foreground">
        {text && <span>{text}</span>}
        <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline">Отворете в {video.name}<ExternalLink className="h-3.5 w-3.5" aria-hidden="true" /></a>
      </figcaption>
    </figure>
  );
};
