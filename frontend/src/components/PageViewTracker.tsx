import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';

import type { Post } from '@/lib/api';
import { API_POSTED_EVENT } from '@/lib/api_auth';
import {
  finishesSomething, readPercent, recordPageView, recordProgress, watchFirstPaint, watchProblems, type Progress,
} from '@/lib/visit-stats';

const TRACK_DELAY_MS = 750;
const IDLE_AFTER_MS = 60_000;
const SIGNS_OF_LIFE = ['pointerdown', 'pointermove', 'keydown', 'scroll'] as const;

const FIELDS = 'textarea, select, input:not([type="search"]), [role="radio"]';

const firstPaint = watchFirstPaint();

const videoIsPlaying = () => [...document.querySelectorAll('video')].some((video) => !video.paused);

/** Counts the opened pages, how long each one was really looked at and how far a post was read. */
export default function PageViewTracker() {
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const previous = useRef(''); // the page before this one, while the site stays open

  useEffect(() => watchProblems(), []);

  useEffect(() => {
    const postId = /^\/post\/(\d+)\/?$/.exec(pathname)?.[1];
    let token: string | null = null;
    let left = false;
    let seconds = 0;
    let deepest: number | null = null;
    let stage: Progress['stage'] = 0;
    const isFirst = !previous.current;
    let reported = '';
    let lastSign = Date.now();

    const alive = () => { lastSign = Date.now(); };
    const report = () => {
      const state = `${seconds}/${deepest}/${stage}`;
      if (!token || !seconds || state === reported) return;
      reported = state;
      const load = isFirst ? firstPaint() : undefined;
      recordProgress(token, { seconds, read_percent: deepest, stage, ...(load !== undefined && { load_ms: load }) });
    };
    const reportWhenHidden = () => { if (document.visibilityState === 'hidden') report(); };

    // A draft on its secret address is not a visit, and the address must not be kept anywhere.
    const timer = pathname.startsWith('/preview/') ? undefined : window.setTimeout(() => {
      const before = previous.current;
      previous.current = pathname;
      recordPageView(pathname, before)
        .then((received) => {
          token = received;
          if (left) report(); // the visitor was faster than the answer
          if (!postId) return;
          queryClient.setQueryData<Post | null>(['post', postId], (current) => (
            current
              ? { ...current, views_this_month: (current.views_this_month ?? 0) + 1 }
              : current
          ));
        })
        .catch(() => {
          // Analytics must never interrupt navigation or show an error to visitors.
        });
    }, TRACK_DELAY_MS);

    // Once a second: a second counts only while the page is on the screen and somebody is there.
    const clock = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      if (Date.now() - lastSign > IDLE_AFTER_MS && !videoIsPlaying()) return;
      seconds += 1;
      const percent = postId ? readPercent() : null;
      if (percent !== null) deepest = Math.max(deepest ?? 0, percent);
    }, 1000);

    // „Started“: something was typed or chosen on the page itself. „Finished“: the site accepted it.
    const started = ({ target }: Event) => {
      if (stage === 0 && target instanceof Element && target.closest(FIELDS) && target.closest('main')) stage = 1;
    };
    const posted = (event: Event) => {
      if (finishesSomething((event as CustomEvent<string>).detail)) stage = 2;
    };
    document.addEventListener('input', started);
    document.addEventListener('click', started);
    window.addEventListener(API_POSTED_EVENT, posted);
    SIGNS_OF_LIFE.forEach((name) => window.addEventListener(name, alive, { passive: true }));
    document.addEventListener('visibilitychange', reportWhenHidden);
    window.addEventListener('pagehide', report);
    return () => {
      left = true;
      window.clearTimeout(timer);
      window.clearInterval(clock);
      SIGNS_OF_LIFE.forEach((name) => window.removeEventListener(name, alive));
      document.removeEventListener('input', started);
      document.removeEventListener('click', started);
      window.removeEventListener(API_POSTED_EVENT, posted);
      document.removeEventListener('visibilitychange', reportWhenHidden);
      window.removeEventListener('pagehide', report);
      report();
    };
  }, [pathname, queryClient]);

  return null;
}
