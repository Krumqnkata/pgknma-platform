import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';

import type { Post } from '@/lib/api';
import { readPercent, recordPageView, recordProgress } from '@/lib/visit-stats';

const TRACK_DELAY_MS = 750;
const IDLE_AFTER_MS = 60_000;
const SIGNS_OF_LIFE = ['pointerdown', 'pointermove', 'keydown', 'scroll'] as const;

const videoIsPlaying = () => [...document.querySelectorAll('video')].some((video) => !video.paused);

/** Counts the opened pages, how long each one was really looked at and how far a post was read. */
export default function PageViewTracker() {
  const { pathname } = useLocation();
  const queryClient = useQueryClient();

  useEffect(() => {
    const postId = /^\/post\/(\d+)\/?$/.exec(pathname)?.[1];
    let token: string | null = null;
    let left = false;
    let seconds = 0;
    let deepest: number | null = null;
    let reported = '';
    let lastSign = Date.now();

    const alive = () => { lastSign = Date.now(); };
    const report = () => {
      const state = `${seconds}/${deepest}`;
      if (!token || !seconds || state === reported) return;
      reported = state;
      recordProgress(token, seconds, deepest);
    };
    const reportWhenHidden = () => { if (document.visibilityState === 'hidden') report(); };

    const timer = window.setTimeout(() => {
      recordPageView(pathname)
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

    SIGNS_OF_LIFE.forEach((name) => window.addEventListener(name, alive, { passive: true }));
    document.addEventListener('visibilitychange', reportWhenHidden);
    window.addEventListener('pagehide', report);
    return () => {
      left = true;
      window.clearTimeout(timer);
      window.clearInterval(clock);
      SIGNS_OF_LIFE.forEach((name) => window.removeEventListener(name, alive));
      document.removeEventListener('visibilitychange', reportWhenHidden);
      window.removeEventListener('pagehide', report);
      report();
    };
  }, [pathname, queryClient]);

  return null;
}
