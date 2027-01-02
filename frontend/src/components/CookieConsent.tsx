import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Check, ChevronDown, Info, X } from "lucide-react";
import { Link } from "react-router-dom";
import { CookieArt } from "@/components/CookieArt";
import { recordConsent, getLatestPrivacyPolicyVersion } from '@/lib/api';
import { liftTeamBar, setCookieWindowOpen } from '@/lib/one-prompt';
import {
  CONSENT_COOKIE_NAME,
  clearConsentCookie,
  onOpenCookieWindow,
  readConsentCookie,
  useCookieChoice,
  writeConsentCookie,
  type ConsentStatus,
} from '@/lib/cookie-consent';

// Must match what the site really does and section 9 of the privacy policy.
// tests/e2e/site-smoke.spec.ts checks the cookie list on a fresh visit.
const cookieDetails = [
  {
    title: "Само нужните",
    icon: Check,
    iconClassName: "bg-primary/10 text-primary",
    points: [
      "Бисквитката cookieConsent помни избора ви от този прозорец за 90 дни.",
      "Бисквитка за вход в раздела за валентинки, само ако влезете там.",
      "Входът в профила, темата и настройките за достъпност се пазят в браузъра, не като бисквитки.",
      "Видео, песен или карта от друг сайт се зарежда чак когато натиснете бутона ѝ.",
    ],
  },
  {
    title: "Приемам всички",
    icon: Info,
    iconClassName: "bg-muted text-foreground",
    points: [
      "Видеата, песните и картите се зареждат сами. Идват от YouTube, Spotify, Instagram, Facebook, TikTok, OpenStreetMap и други сайтове, вградени в публикациите.",
      "Тези сайтове виждат IP адреса ви и могат да запазят свои бисквитки, също и за реклама.",
      "Ако нямате 14 години, попитайте родител, преди да изберете това.",
    ],
  },
  {
    title: "Какво не ползваме",
    icon: X,
    iconClassName: "bg-muted text-foreground",
    points: [
      "Нямаме бисквитки за аналитика.",
      "Нямаме бисквитки за реклама и не ползваме Google Analytics.",
      "Google и Cloudflare могат да ползват свои бисквитки, когато отворите вход или форма.",
    ],
  },
  {
    title: "Какво броим без бисквитки",
    icon: Info,
    iconClassName: "bg-muted text-foreground",
    points: [
      "Броим на нашия сървър кои страници се отварят, откъде идват хората, докъде се чете, споделянията, видеата, търсенията и грешките, за да виждаме кое е полезно и какво не работи.",
      "Записваме и вида на устройството, операционната система, браузъра, оператора и приблизителния град на мрежата.",
      "Това не ползва бисквитки и не записва кой сте, нито IP адреса ви. Екипът вижда само общи числа, а малките групи са скрити. Записите се изтриват след 90 дни, остават само общи сборове.",
    ],
  },
];

const CookieConsent = () => {
  const choice = useCookieChoice();
  const [isVisible, setIsVisible] = useState(false);
  const [policyVersion, setPolicyVersion] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const windowRef = useRef<HTMLDivElement | null>(null);
  /** What opened the window by hand; the focus goes back there. */
  const openedFrom = useRef<HTMLElement | null>(null);

  const setWindow = useCallback((node: HTMLDivElement | null) => { windowRef.current = node; liftTeamBar(node); }, []);

  const save = useCallback(async (status: ConsentStatus, version: string) => {
    writeConsentCookie({ status, policyVersion: version, recorded: false });
    try {
      await recordConsent({ consent_status: status, policy_version: version });
      // Another choice may have been made while this one was on its way.
      const now = readConsentCookie();
      if (now?.status === status && now.policyVersion === version) writeConsentCookie({ ...now, recorded: true });
    } catch (error) {
      console.error('Изборът за бисквитките не стигна до сървъра. Ще опитаме пак при следващото отваряне.', error);
    }
  }, []);

  const loadPolicyVersion = useCallback(async () => {
    const latestVersion = await getLatestPrivacyPolicyVersion().catch(() => null);
    setPolicyVersion(latestVersion);
    const consent = readConsentCookie();
    if (!latestVersion) {
      // A choice that is already made still holds; nobody is asked again because of a bad connection.
      if (!consent) setIsVisible(true);
      return;
    }
    // Remove the old, non-expiring implementation during migration.
    localStorage.removeItem(CONSENT_COOKIE_NAME);
    if (consent?.policyVersion !== latestVersion) {
      clearConsentCookie();
      setIsVisible(true);
    } else if (!consent.recorded) {
      void save(consent.status, latestVersion);
    }
  }, [save]);

  useEffect(() => {
    void loadPolicyVersion();
  }, [loadPolicyVersion]);

  useEffect(() => onOpenCookieWindow(() => {
    openedFrom.current = document.activeElement as HTMLElement | null;
    setIsVisible(true);
    // It may be open already, or is drawn right after this.
    requestAnimationFrame(() => windowRef.current?.focus());
  }), []);

  useEffect(() => {
    setCookieWindowOpen(isVisible);
    return () => setCookieWindowOpen(false);
  }, [isVisible]);

  const close = () => {
    setIsVisible(false);
    setDetailsOpen(false);
    if (openedFrom.current?.isConnected) openedFrom.current.focus({ preventScroll: true });
    openedFrom.current = null;
  };

  const choose = (status: ConsentStatus) => {
    if (!policyVersion) return;
    void save(status, policyVersion);
    close();
  };

  if (!isVisible) return null;

  return (
    <div
      ref={setWindow}
      role="region"
      aria-label="Бисквитки"
      tabIndex={-1}
      className="fixed bottom-[calc(var(--site-bottom-clearance)+0.75rem)] left-3 right-3 z-40 mx-auto max-w-3xl rounded-2xl border border-border bg-card/95 p-3 shadow-2xl shadow-slate-950/20 outline-none backdrop-blur-md motion-safe:animate-in motion-safe:slide-in-from-bottom-4 sm:p-4"
    >
      <CookieArt className="pointer-events-none absolute -top-5 right-5 h-9 w-9 rotate-12 drop-shadow-md sm:-top-6 sm:h-11 sm:w-11" />
      <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-5">
        <div className="flex min-w-0 items-start gap-3">
          <CookieArt bitten className="art-wiggle mt-0.5 hidden sm:block sm:h-14 sm:w-14" />
          <div className="min-w-0">
            <p className="text-sm leading-snug text-muted-foreground">
              {policyVersion
                ? "Нашите бисквитки са само нужните. Видеа, песни и карти от YouTube, Spotify и други сайтове могат да добавят свои."
                : "Настройките за бисквитки не се заредиха. Проверете връзката си и опитайте отново."}
            </p>
            {policyVersion && (
              <div className="mt-0.5 flex flex-wrap items-center gap-x-4">
                <button
                  type="button"
                  aria-expanded={detailsOpen}
                  aria-controls="cookie-details"
                  onClick={() => setDetailsOpen((open) => !open)}
                  className="inline-flex min-h-6 items-center gap-1 rounded text-sm font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-8"
                >
                  За какво са бисквитките?
                  <ChevronDown className={`h-4 w-4 transition-transform motion-reduce:transition-none ${detailsOpen ? "rotate-180" : ""}`} aria-hidden="true" />
                </button>
                {choice && <p className="text-sm text-foreground">Сега: <strong>{choice === 'ACCEPTED' ? 'Приемам всички' : 'Само нужните'}</strong></p>}
                {choice && <button type="button" onClick={close} className="min-h-6 rounded text-sm font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-8">Затворете</button>}
              </div>
            )}
          </div>
        </div>
        {policyVersion ? (
          // Refusing must look the same and be as easy as accepting.
          <div className="grid w-full shrink-0 grid-cols-2 gap-2 sm:w-auto">
            <Button className="min-h-11 px-3" variant="outline" onClick={() => choose('REJECTED')}>Само нужните</Button>
            <Button className="min-h-11 px-3" variant="outline" onClick={() => choose('ACCEPTED')}>Приемам всички</Button>
          </div>
        ) : (
          <div className="flex w-full shrink-0 gap-2 sm:w-auto">
            <Button variant="outline" className="flex-1 sm:flex-none" onClick={close}>Затворете засега</Button>
            <Button className="flex-1 sm:flex-none" onClick={() => void loadPolicyVersion()}>Опитайте отново</Button>
          </div>
        )}
      </div>
      {detailsOpen && policyVersion && (
        <div id="cookie-details" className="mt-3 max-h-[45dvh] sm:max-h-[60dvh] overflow-y-auto overscroll-contain border-t border-border pt-3 text-sm">
          <div className="grid gap-3 sm:grid-cols-2">
            {cookieDetails.map(({ title, icon: Icon, iconClassName, points }) => (
              <section key={title} aria-label={title}>
                <h2 className="flex items-center gap-2 text-sm font-bold text-foreground">
                  <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${iconClassName}`}>
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  {title}
                </h2>
                <ul className="mt-1.5 space-y-1 pl-7 leading-snug text-muted-foreground">
                  {points.map((point) => <li key={point}>{point}</li>)}
                </ul>
              </section>
            ))}
          </div>
          <p className="mt-3 leading-snug text-muted-foreground">
            Можете да смените избора си по всяко време от „Бисквитки“ най-долу на страницата. Вече запазени бисквитки на други сайтове се трият от настройките на браузъра. При „Приемам всички“ записваме избора заедно с IP адреса ви, за да можем да го докажем, а при „Само нужните“ – без него. Пазим записа до 90 дни.{' '}
            <Link to='/privacy-policy' className="font-medium text-primary underline underline-offset-4 hover:no-underline">Политика за поверителност</Link>
          </p>
        </div>
      )}
    </div>
  );
};

export default CookieConsent;
