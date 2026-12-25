/** Videos of other sites, shown from their ordinary address. */
export interface LinkedVideo {
  service: "youtube" | "instagram" | "facebook" | "tiktok";
  name: string;
  /** What is opened in the frame. */
  embed: string;
  /** Height for a width of one hundred; without it the frame has a height of its own. */
  ratio?: number;
  height?: number;
  cover?: string;
}

const numbers = (text: string) => {
  const [, hours = 0, minutes = 0, seconds = 0] = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$/.exec(text) ?? [];
  return Number(hours) * 3600 + Number(minutes) * 60 + Number(seconds);
};

/** The video behind an address, or null when it is not one of the four known sites. */
export const videoFrom = (address: string): LinkedVideo | null => {
  let url: URL;
  try {
    url = new URL(address.trim());
  } catch {
    return null;
  }
  if (!/^https?:$/.test(url.protocol)) return null;
  const host = url.hostname.replace(/^(www|m|web)\./, "");
  const path = url.pathname;

  if (["youtube.com", "youtube-nocookie.com", "youtu.be"].includes(host)) {
    const id = host === "youtu.be" ? path.slice(1).split("/")[0] : url.searchParams.get("v") ?? /^\/(?:shorts|live|embed|v)\/([\w-]+)/.exec(path)?.[1];
    if (!id || !/^[\w-]{11}$/.test(id)) return null;
    const start = numbers(url.searchParams.get("t") ?? url.searchParams.get("start") ?? "");
    return {
      service: "youtube", name: "YouTube", embed: `https://www.youtube-nocookie.com/embed/${id}?rel=0${start ? `&start=${start}` : ""}`,
      ratio: path.startsWith("/shorts/") ? 177.78 : 56.25, cover: `https://i.ytimg.com/vi/${id}/hqdefault.jpg`,
    };
  }
  if (host === "instagram.com") {
    const [, kind, id] = /^\/(?:[\w.]+\/)?(p|reel|reels|tv)\/([\w-]+)/.exec(path) ?? [];
    return id ? { service: "instagram", name: "Instagram", embed: `https://www.instagram.com/${kind === "p" ? "p" : "reel"}/${id}/embed/`, height: 720 } : null;
  }
  if (host === "facebook.com" || host === "fb.watch") {
    if (path === "/" || path.startsWith("/plugins/")) return null;
    const isVideo = host === "fb.watch" || /\/(videos|watch|reel|share\/[vr])(\/|$)/.test(path);
    const href = encodeURIComponent(url.href);
    return isVideo
      ? { service: "facebook", name: "Facebook", embed: `https://www.facebook.com/plugins/video.php?href=${href}&show_text=false`, ratio: /\/(reel|share\/r)\//.test(path) ? 177.78 : 56.25 }
      : { service: "facebook", name: "Facebook", embed: `https://www.facebook.com/plugins/post.php?href=${href}&show_text=true`, height: 640 };
  }
  if (host === "tiktok.com") {
    const id = /\/(?:video|v|embed|player\/v1)\/(?:v2\/)?(\d{6,})/.exec(path)?.[1];
    return id ? { service: "tiktok", name: "TikTok", embed: `https://www.tiktok.com/player/v1/${id}?rel=0`, ratio: 177.78 } : null;
  }
  return null;
};

/** In a text a video and a button are ordinary links with one of these titles: [Концертът](https://youtu.be/… "видео"). */
export const VIDEO_LINK = "видео";
export const BUTTON_LINK = "бутон";

/** Coloured boxes: a quote that starts with [!TIP], as on GitHub. */
export const CALLOUTS = { important: "Важно", deadline: "Срок", tip: "Съвет" } as const;
export type CalloutKind = keyof typeof CALLOUTS;
export const calloutKind = (text: string): CalloutKind | null => {
  const kind = /^\s*\[!(\w+)\]/.exec(text)?.[1].toLowerCase();
  return kind && kind in CALLOUTS ? kind as CalloutKind : null;
};
