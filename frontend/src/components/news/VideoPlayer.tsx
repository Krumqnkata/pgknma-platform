import "@videojs/react/video/skin.css";

import type { CSSProperties } from "react";
import { createI18n, registerI18n } from "@videojs/react/i18n";
import bulgarian from "@videojs/react/i18n/locales/bg";
import { Video, VideoPlayer as Player, VideoSkin } from "@videojs/react/video";

import type { PostVideo } from "@/lib/api";

// The shipped texts say „медия“; for a video on this site they can be plainer.
registerI18n("bg", {
  ...bulgarian,
  buttons: { ...bulgarian.buttons, play: "Пуснете", replay: "Пуснете отначало" },
  cast: { start: "Пуснете на телевизора", stop: "Спрете на телевизора", connecting: "Свързване…" },
  container: { label: "Видео плейър" },
  errors: {
    ...bulgarian.errors,
    aborted: "Видеото спря, преди да се зареди.",
    network: "Връзката прекъсна. Проверете интернета и презаредете страницата.",
    decode: "Видеото не може да се пусне в този браузър. Обновете го или опитайте с друг.",
    source: "Видеото не можа да се зареди. Презаредете страницата и опитайте пак.",
    title: "Видеото не тръгна",
    unexpected: "Презаредете страницата и опитайте пак.",
  },
});

// The page is only in Bulgarian, so the other languages of the player stay out of the build.
const { I18nProvider } = createI18n();

const STYLE = {
  width: "100%",
  height: "100%",
  "--media-accent-color": "hsl(var(--primary))",
  "--media-accent-text-color": "hsl(var(--primary-foreground))",
  "--media-border-radius": "1rem",
  "--media-border-color": "hsl(var(--border) / 0.6)",
  "--media-focus-ring-color": "hsl(var(--ring))",
  "--media-font-family": "'Sofia Sans Variable', sans-serif",
} as CSSProperties;

interface VideoPlayerProps {
  video: PostVideo;
  label: string;
}

/** The player with its controls. Loaded only on pages with a video: see PostVideos. */
const VideoPlayer = ({ video, label }: VideoPlayerProps) => (
  <I18nProvider locale="bg">
    <Player poster={video.poster_url ?? undefined}>
      <VideoSkin style={STYLE}>
        <Video src={video.video_url} preload={video.poster_url ? "none" : "metadata"} playsInline aria-label={label} />
      </VideoSkin>
    </Player>
  </I18nProvider>
);

export default VideoPlayer;
