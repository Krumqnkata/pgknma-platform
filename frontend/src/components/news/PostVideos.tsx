import { Component, lazy, Suspense, type CSSProperties, type ReactNode } from "react";

import type { PostVideo } from "@/lib/api";

const VideoPlayer = lazy(() => import("@/components/news/VideoPlayer"));

/** When the player cannot be loaded, the video still plays with the browser's own controls. */
class PlayerBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/** The whole video fits on the screen, also when it was filmed upright with a phone. */
const frameStyle = ({ width, height }: PostVideo): CSSProperties => {
  const ratio = width && height ? width / height : 16 / 9;
  return { aspectRatio: String(ratio), width: `min(100%, ${(ratio * 80).toFixed(2)}svh, ${(ratio * 46).toFixed(2)}rem)` };
};

interface PostVideosProps {
  videos: PostVideo[];
  postTitle: string;
}

/** Videos of an article. Nothing but the poster is downloaded before the reader presses play. */
export const PostVideos = ({ videos, postTitle }: PostVideosProps) => {
  if (videos.length === 0) return null;

  return (
    <section aria-labelledby="post-videos-title" className="mt-12 print:hidden">
      <h2 id="post-videos-title" className="mb-5 text-2xl font-black tracking-tight sm:text-3xl">
        {videos.length === 1 ? "Видео" : "Видеа"}
      </h2>
      <div className="space-y-8">
        {videos.map((video, index) => {
          const label = video.title || `Видео${videos.length > 1 ? ` ${index + 1}` : ""} към „${postTitle}“`;
          const poster = video.poster_url ?? undefined;
          return (
            <figure key={video.id}>
              <div style={frameStyle(video)} className="relative mx-auto overflow-hidden rounded-2xl bg-black shadow-lg">
                <PlayerBoundary
                  fallback={(
                    <video
                      controls
                      playsInline
                      preload={poster ? "none" : "metadata"}
                      src={video.video_url}
                      poster={poster}
                      aria-label={label}
                      className="h-full w-full object-contain"
                    />
                  )}
                >
                  <Suspense fallback={poster && <img src={poster} alt="" className="h-full w-full object-contain" />}>
                    <VideoPlayer video={video} label={label} />
                  </Suspense>
                </PlayerBoundary>
              </div>
              {video.title && (
                <figcaption className="mt-3 text-center text-sm text-muted-foreground">{video.title}</figcaption>
              )}
            </figure>
          );
        })}
      </div>
    </section>
  );
};
