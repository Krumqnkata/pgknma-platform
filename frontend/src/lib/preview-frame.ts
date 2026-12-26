/**
 * The forms of the admin show the site next to them in a frame (static/admin/js/site_preview.js) and
 * send it what is being written. Such a page shows only that: it is not a visit.
 */
import { useEffect, useState } from "react";

const NAME = "site-preview";

export const isPreviewFrame = window.name === NAME && window.parent !== window;

/** One thing of the admin with a card on the site (components/preview/RecordPreview.tsx). */
export interface PreviewRecord { type: "event" | "poll" | "notification" | "mission" | "badge" | "reward"; record: Record<string, unknown> }

export type PreviewMessage =
  | { kind: "content"; documents: Record<string, Record<string, unknown>> }
  | { kind: "post"; post: Record<string, unknown>; view: "article" | "card" }
  | { kind: "page"; page: Record<string, unknown> }
  | { kind: "around"; page: Record<string, unknown> }
  | ({ kind: "record" } & PreviewRecord);

/** What is being written is not checked by the server yet: an address that would run something is left out. */
const withoutScripts = <T>(value: T): T => {
  if (typeof value === "string") return (/^\s*(javascript|vbscript|data:text\/html)/i.test(value) ? "" : value) as T;
  if (Array.isArray(value)) return value.map(withoutScripts) as T;
  return value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([key, inner]) => [key, withoutScripts(inner)])) as T : value;
};

/** The last thing of this kind that the form has sent. Only the admin of the same site is listened to. */
export const usePreviewMessage = <K extends PreviewMessage["kind"]>(kind: K) => {
  const [message, setMessage] = useState<Extract<PreviewMessage, { kind: K }> | null>(null);

  useEffect(() => {
    if (!isPreviewFrame) return undefined;
    const receive = ({ origin, source, data }: MessageEvent) => {
      if (origin !== window.location.origin || source !== window.parent || data?.to !== NAME || data.kind !== kind) return;
      setMessage(withoutScripts(data as Extract<PreviewMessage, { kind: K }>));
    };
    window.addEventListener("message", receive);
    window.parent.postMessage({ from: NAME, kind }, window.location.origin); // „I am ready for it“
    return () => window.removeEventListener("message", receive);
  }, [kind]);

  return message;
};

/** In the frame nothing leads away and nothing is sent. */
export const keepPreviewStill = () => {
  if (!isPreviewFrame) return;
  const stop = (event: Event) => {
    if (event.type === "submit" || (event.target instanceof Element && event.target.closest("a[href]"))) event.preventDefault();
  };
  window.addEventListener("message", ({ origin, source, data }) => {
    if (origin !== window.location.origin || source !== window.parent || data?.to !== NAME || data.kind !== "look") return;
    const place = String(data.place);
    const found = [...document.querySelectorAll<HTMLElement>("[data-place]")].find(({ dataset }) => dataset.place === place || dataset.place?.startsWith(`${place}/`));
    if (!found) return;
    found.scrollIntoView({ block: "center", behavior: "smooth" });
    found.animate([{ backgroundColor: "rgb(251 191 36 / 0.45)" }, { backgroundColor: "transparent" }], 1400);
  });
  document.addEventListener("click", stop, true);
  document.addEventListener("submit", stop, true);
};
