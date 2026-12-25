import { apiUrl, siteFetch } from '@/lib/api_auth';

/**
 * What the site counts about a visit. No cookie and no account; only where the visit came from
 * waits in the tab until its first page is counted. The server knows only the page, the time,
 * where the visit came from and the kind of device.
 */

type ActionKind = 'share' | 'video' | 'video_end' | 'gallery' | 'search' | 'search_empty' | 'error' | 'not_found' | 'broken';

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

const VISIT_KEY = 'pgknma-visit';

/**
 * Where the visit came from, or null when this page is not its start. Written by the script in
 * index.html only for a link from elsewhere or a typed address, not for a refresh of the page.
 */
const takeVisit = () => {
  try {
    const referrer = sessionStorage.getItem(VISIT_KEY);
    sessionStorage.removeItem(VISIT_KEY);
    return referrer;
  } catch {
    return null;
  }
};

const keepVisit = (referrer: string) => {
  try { sessionStorage.setItem(VISIT_KEY, referrer); } catch { /* counted as an ordinary page */ }
};

/** Counts an opened page. Returns the token for its reading time, or null if it was not counted. */
export async function recordPageView(path: string, previous = ''): Promise<string | null> {
  const referrer = takeVisit();
  const entry = referrer !== null;
  const response = await send('/api/analytics/page-view/', {
    path,
    entry,
    ...(previous && { previous }),
    ...(entry && {
      referrer: referrer.slice(0, 2000),
      campaign: (new URLSearchParams(window.location.search).get('utm_source') ?? '').slice(0, 60),
    }),
  }).catch((error: unknown) => {
    // The connection was dropped: the next page starts the visit instead.
    if (entry) keepVisit(referrer);
    throw error;
  });
  if (!response.ok) throw new Error('Page view could not be recorded.');
  const { token } = await response.json() as { token?: string | null };
  return token ?? null;
}

export interface Progress {
  seconds: number;
  read_percent: number | null;
  /** 0 opened, 1 started to fill something in, 2 finished it. */
  stage: 0 | 1 | 2;
  load_ms?: number;
}

export function recordProgress(token: string, progress: Progress) {
  quietly(send('/api/analytics/progress/', { token, ...progress }));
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

/** What was sent successfully means that something on the page is finished. */
const FINISHED = [
  /\/api\/poll\/submit\//, /\/api\/auth\/(?:register|token|login|google)\/?$/, /\/api\/bell-song-suggestions\/submit\//,
  /\/api\/songs\/\d+\/vote\//, /\/api\/memes\//, /\/api\/contact\//, /\/api\/posts\/\d+\/comments\/add\//,
];
export const finishesSomething = (url: string) => FINISHED.some((pattern) => pattern.test(url));

/** When the largest thing on the first page was drawn: that is when it „has opened“ for a person. */
export function watchFirstPaint(): () => number | undefined {
  let time: number | undefined;
  try {
    new PerformanceObserver((list) => {
      const last = list.getEntries().slice(-1)[0];
      if (last) time = Math.round(last.startTime);
    }).observe({ type: 'largest-contentful-paint', buffered: true });
  } catch { /* an older browser does not measure it */ }
  return () => time;
}

const MOST_PROBLEMS = 3; // for one opening of the site; the rest say the same

/** Errors that people meet but nobody tells us about. Without the page, the account or what was typed. */
export function watchProblems(): () => void {
  const seen = new Set<string>();
  const report = (kind: 'error' | 'broken', detail: string) => {
    if (!detail || seen.has(detail) || seen.size >= MOST_PROBLEMS) return;
    seen.add(detail);
    recordAction({ kind, detail: detail.slice(0, 160) });
  };
  const ours = (address: string) => address.startsWith(`${window.location.origin}/`);
  const onError = (event: ErrorEvent | Event) => {
    if (event instanceof ErrorEvent) {
      // Extensions of the browser and other sites are not our problem.
      if (event.filename && ours(event.filename)) report('error', event.message);
    } else if (event.target instanceof HTMLImageElement && ours(event.target.src)) {
      report('broken', new URL(event.target.src).pathname);
    }
  };
  const onRejection = ({ reason }: PromiseRejectionEvent) => {
    if (reason instanceof TypeError || reason instanceof ReferenceError) {
      if (!/fetch|network|load/i.test(reason.message)) report('error', `${reason.name}: ${reason.message}`);
    }
  };
  window.addEventListener('error', onError, true);
  window.addEventListener('unhandledrejection', onRejection);
  return () => {
    window.removeEventListener('error', onError, true);
    window.removeEventListener('unhandledrejection', onRejection);
  };
}
