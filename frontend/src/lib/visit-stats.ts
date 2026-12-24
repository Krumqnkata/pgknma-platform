import { apiUrl, siteFetch } from '@/lib/api_auth';

/**
 * What the site counts about a visit. No cookie, nothing kept in the browser, no account:
 * the server knows only the page, the time, where the visit came from and the kind of device.
 */

type ActionKind = 'share' | 'video' | 'video_end' | 'gallery' | 'search' | 'search_empty';

interface SiteAction {
  kind: ActionKind;
  post?: number;
  detail?: string;
  value?: number;
}

// siteFetch, not apiRequest: the account of the visitor is not sent at all.
const send = (path: string, body: unknown) => siteFetch(apiUrl(path), {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
  keepalive: true, // it is also sent while the page is closing
});

// Counting must never interrupt anything or show an error to visitors.
const quietly = (request: Promise<unknown>) => { void request.catch(() => undefined); };

/** A visit starts with a link from elsewhere or a typed address, not with a refresh of the page. */
const startsVisit = () => {
  const [navigation] = performance.getEntriesByType?.('navigation') as PerformanceNavigationTiming[] ?? [];
  return navigation?.type !== 'reload' && !document.referrer.startsWith(`${window.location.origin}/`);
};

let firstPage = true;

/** Counts an opened page. Returns the token for its reading time, or null if it was not counted. */
export async function recordPageView(path: string): Promise<string | null> {
  const entry = firstPage && startsVisit();
  firstPage = false;
  const response = await send('/api/analytics/page-view/', {
    path,
    entry,
    ...(entry && {
      referrer: document.referrer.slice(0, 2000),
      campaign: (new URLSearchParams(window.location.search).get('utm_source') ?? '').slice(0, 60),
    }),
  });
  if (!response.ok) throw new Error('Page view could not be recorded.');
  const { token } = await response.json() as { token?: string | null };
  return token ?? null;
}

export function recordProgress(token: string, seconds: number, readPercent: number | null) {
  quietly(send('/api/analytics/progress/', { token, seconds, read_percent: readPercent }));
}

export function recordAction(action: SiteAction) {
  quietly(send('/api/analytics/action/', action));
}

/** How much of the text (`[data-reading]`) has passed the bottom of the screen, 0–100. */
export function readPercent(): number | null {
  const text = document.querySelector('[data-reading]');
  if (!text) return null;
  const { top, height } = text.getBoundingClientRect();
  if (!height) return null;
  return Math.round(Math.min(Math.max((window.innerHeight - top) / height, 0), 1) * 100);
}
