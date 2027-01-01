import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BellRing, Loader2, X } from 'lucide-react';
import { useLocation } from 'react-router-dom';

import { Button } from '@/components/ui/button';
import { useSettings } from '@/hooks/use-settings';
import { useToast } from '@/hooks/use-toast';
import { getPushConfig } from '@/lib/api';
import { COOKIE_CONSENT_EVENT, readConsentCookie } from '@/lib/cookie-consent';
import { closeForNow, isClosedForNow, liftTeamBar, useAskTurn } from '@/lib/one-prompt';
import {
  currentPushRegistration,
  isPushSupported,
  subscribeToPush,
} from '@/lib/push-notifications';

const DISMISSED_AT_KEY = 'pgknma-push-prompt-dismissed-at-v1';
const SESSION_PAGE_COUNT_KEY = 'pgknma-push-prompt-page-count-v1';

export default function PushOptInPrompt() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { settings } = useSettings();
  const supported = isPushSupported();
  const [visible, setVisible] = useState(false);
  const [dismissed, setDismissed] = useState(() => isClosedForNow(DISMISSED_AT_KEY));
  // Never stack this prompt on top of the cookie banner on a first visit.
  const [cookieChoiceMade, setCookieChoiceMade] = useState(() => readConsentCookie() !== null);
  const countedPath = useRef('');
  const permissionDenied = supported && Notification.permission === 'denied';

  useEffect(() => {
    if (cookieChoiceMade) return undefined;
    const handleConsent = () => setCookieChoiceMade(true);
    window.addEventListener(COOKIE_CONSENT_EVENT, handleConsent);
    return () => window.removeEventListener(COOKIE_CONSENT_EVENT, handleConsent);
  }, [cookieChoiceMade]);

  const configQuery = useQuery({
    queryKey: ['push-config'],
    queryFn: getPushConfig,
    enabled: supported,
    staleTime: 5 * 60_000,
  });
  const subscriptionQuery = useQuery({
    queryKey: ['browser-push-subscription'],
    queryFn: currentPushRegistration,
    enabled: supported,
    retry: 1,
  });

  const isTvPage = location.pathname === '/tv' || location.pathname.startsWith('/tv/');
  const isSubscribed = Boolean(
    subscriptionQuery.data?.subscription && subscriptionQuery.data.registered,
  );

  useEffect(() => {
    if (isTvPage || dismissed || isSubscribed || !supported || permissionDenied || !configQuery.data?.enabled) {
      setVisible(false);
      return;
    }
    let pageCount = Number(sessionStorage.getItem(SESSION_PAGE_COUNT_KEY) || 0);
    if (countedPath.current !== location.pathname) {
      countedPath.current = location.pathname; // an answer about cookies is not a second page
      pageCount += 1;
      sessionStorage.setItem(SESSION_PAGE_COUNT_KEY, String(pageCount));
    }
    // Ask only once the visitor has shown interest (a second page in this visit) and the cookie banner is gone.
    if (pageCount < 2 || !cookieChoiceMade) return;
    const timer = window.setTimeout(() => setVisible(true), 4_000);
    return () => window.clearTimeout(timer);
  }, [configQuery.data?.enabled, cookieChoiceMade, dismissed, isSubscribed, isTvPage, location.pathname, permissionDenied, supported]);

  const enableMutation = useMutation({
    mutationFn: () => subscribeToPush(configQuery.data?.public_key ?? ''),
    onSuccess: async () => {
      setVisible(false);
      localStorage.removeItem(DISMISSED_AT_KEY);
      await queryClient.invalidateQueries({ queryKey: ['browser-push-subscription'] });
      toast({
        title: 'Известията са включени',
        description: 'Темите се избират от „Известия на устройството“ най-долу на сайта.',
      });
    },
    onError: (error: Error) => {
      toast({ title: 'Известията не са включени', description: error.message, variant: 'destructive' });
    },
  });

  const dismiss = () => {
    closeForNow(DISMISSED_AT_KEY);
    setDismissed(true);
    setVisible(false);
  };

  // While the answers are on their way it still may ask, and the other window waits for it.
  const mayAsk = settings.enable_push_prompt && supported && !permissionDenied && !isTvPage && !dismissed && !isSubscribed
    && !configQuery.isError && configQuery.data?.enabled !== false && !subscriptionQuery.isError;
  const isMyTurn = useAskTurn('push', !mayAsk ? 'no' : visible && subscriptionQuery.isSuccess ? 'now' : 'later');
  if (!isMyTurn) return null;

  return (
    <aside
      ref={liftTeamBar}
      className="fixed bottom-[calc(var(--site-bottom-clearance)+0.75rem)] left-3 right-3 z-40 max-w-sm rounded-2xl border border-primary/25 bg-card/95 p-4 shadow-2xl shadow-slate-950/20 backdrop-blur-xl motion-safe:animate-in motion-safe:slide-in-from-bottom-4 md:left-5 md:right-auto"
      aria-label="Включване на известия"
    >
      <button
        type="button"
        onClick={dismiss}
        className="absolute right-2 top-2 rounded-full p-2 text-muted-foreground transition hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label="Затворете подканата за известия"
      >
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
      <div className="flex items-start gap-3 pr-7">
        <span className="rounded-xl bg-primary/10 p-2.5 text-primary" aria-hidden="true">
          <BellRing className="h-5 w-5" />
        </span>
        <div>
          <h2 className="font-black text-foreground">Не пропускайте важните новини</h2>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            Получавайте известия за новини, събития и анкети. Не е необходим профил.
          </p>
        </div>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={dismiss}>
          Не сега
        </Button>
        <Button
          type="button"
          size="sm"
          className="gap-2"
          disabled={enableMutation.isPending}
          onClick={() => enableMutation.mutate()}
        >
          {enableMutation.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
          ) : (
            <BellRing className="h-4 w-4" aria-hidden="true" />
          )}
          Включете
        </Button>
      </div>
    </aside>
  );
}
