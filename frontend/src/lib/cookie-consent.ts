import { useSyncExternalStore } from 'react';

export const CONSENT_COOKIE_NAME = 'cookieConsent';
// The records on the server are deleted after as many days (PERSONAL_DATA_RETENTION_DAYS).
const MAX_AGE_SECONDS = 90 * 24 * 60 * 60;

/**
 * What „Приемам всички“ covers. Raise it when it starts to cover more: everybody is asked again.
 * A cookie without it is from the window before 2027, where the choice changed nothing, so it allows nothing.
 */
const COVERS = 2;

/** ACCEPTED also lets the content of other sites (videos, songs, maps) load by itself. */
export type ConsentStatus = 'ACCEPTED' | 'REJECTED';

export interface StoredConsent {
  status: ConsentStatus;
  policyVersion: string;
  /** Whether the server has the record of the choice; if not, it is sent again on the next visit. */
  recorded: boolean;
}

const listeners = new Set<() => void>();
const tell = () => listeners.forEach((listener) => listener());
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
};

export const readConsentCookie = (): StoredConsent | null => {
  const prefix = `${CONSENT_COOKIE_NAME}=`;
  const rawValue = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix))
    ?.slice(prefix.length);
  if (!rawValue) return null;

  try {
    const { covers, status, policyVersion, recorded } = JSON.parse(decodeURIComponent(rawValue));
    if (covers !== COVERS || !['ACCEPTED', 'REJECTED'].includes(status) || typeof policyVersion !== 'string') return null;
    return { status, policyVersion, recorded: recorded === true };
  } catch {
    return null;
  }
};

export const writeConsentCookie = (consent: StoredConsent) => {
  const value = encodeURIComponent(JSON.stringify({ ...consent, covers: COVERS }));
  const secure = window.location.protocol === 'https:' ? '; Secure' : '';
  document.cookie = `${CONSENT_COOKIE_NAME}=${value}; Max-Age=${MAX_AGE_SECONDS}; Path=/; SameSite=Lax${secure}`;
  tell();
};

export const clearConsentCookie = () => {
  document.cookie = `${CONSENT_COOKIE_NAME}=; Max-Age=0; Path=/; SameSite=Lax`;
  tell();
};

/** The choice of the visitor, or null before it is made. */
export const useCookieChoice = (): ConsentStatus | null => (
  useSyncExternalStore(subscribe, () => readConsentCookie()?.status ?? null)
);

const OPEN_EVENT = 'pgknma:open-cookies';

/** Opens the cookie window again, so the choice can be changed as easily as it was made. */
export const openCookieWindow = () => window.dispatchEvent(new Event(OPEN_EVENT));
export const onOpenCookieWindow = (listener: () => void) => {
  window.addEventListener(OPEN_EVENT, listener);
  return () => window.removeEventListener(OPEN_EVENT, listener);
};
