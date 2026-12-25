const ACCESS_TOKEN_KEY = "accessToken";
const REFRESH_TOKEN_KEY = "refreshToken";
/** When the access token came, by the clock of this device: the clock may be wrong, but it is wrong evenly. */
const RECEIVED_AT_KEY = "accessTokenReceivedAt";

export const getAccessToken = () => localStorage.getItem(ACCESS_TOKEN_KEY);
export const getRefreshToken = () => localStorage.getItem(REFRESH_TOKEN_KEY);
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export const apiUrl = (path: string) => {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE_URL}${path}`;
};

export const resolveApiUrl = (url: string | null | undefined) => {
  if (!url || /^(https?:|data:|blob:)/i.test(url)) return url || "";
  return apiUrl(url);
};

export const setTokens = (accessToken: string, refreshToken: string) => {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  localStorage.setItem(RECEIVED_AT_KEY, String(Date.now()));
};

export const forgetTokens = () => {
  [ACCESS_TOKEN_KEY, REFRESH_TOKEN_KEY, RECEIVED_AT_KEY, "user"].forEach((key) => localStorage.removeItem(key));
};

/** Written by the admin (static/admin/js/admin_frame.js) while somebody is signed in there. */
const ADMIN_OPEN_KEY = "pgknma-admin-open";

/** Whoever is in the admin is signed in on the site too. Returns the answer of a sign-in, or null. */
export const signInFromAdmin = async <T>(): Promise<T | null> => {
  const csrf = /(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1];
  if (!csrf || localStorage.getItem(ADMIN_OPEN_KEY) === null) return null;
  const response = await siteFetch(apiUrl("/api/auth/from-admin/"), {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf },
  });
  if (response.ok) return await response.json() as T;
  if (response.status !== 429) localStorage.removeItem(ADMIN_OPEN_KEY); // out of the admin as well
  return null;
};

const clearAuth = (message: string) => {
  forgetTokens();
  window.dispatchEvent(new CustomEvent("auth:session-ended", {
    detail: { message },
  }));
};

const requestHeaders = (init: RequestInit | undefined, token: string | null): Headers => {
  const headers = new Headers(init?.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init?.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
};

const originalFetch = window.fetch;

/** Sent after every accepted POST; the statistics learn from it that a form was finished. */
export const API_POSTED_EVENT = "api:posted";

const readableError = (error: unknown, message: string) => {
  if (error instanceof DOMException && error.name === "AbortError") return error;
  console.error(error);
  return new Error(message);
};

/**
 * fetch whose errors can be shown to people. The browser's own are in English
 * („Failed to fetch“, „Unexpected token '<'…“).
 */
export const siteFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  let response: Response;
  try {
    response = await originalFetch(input, init);
  } catch (error) {
    throw readableError(error, "Няма връзка със сайта. Проверете интернета и опитайте пак.");
  }
  if (response.ok && init?.method === "POST") {
    window.dispatchEvent(new CustomEvent(API_POSTED_EVENT, { detail: String(input) }));
  }
  const readJson = response.json.bind(response);
  response.json = () => readJson().catch((error: unknown) => {
    throw readableError(error, "Отговорът на сайта не пристигна цял. Презаредете страницата и опитайте пак.");
  });
  return response;
};

const SESSION_ENDED = "Сесията изтече или е прекратена от друго устройство. Влезте отново.";

/** Whether the token is at its end. It is asked about before a request, so the request is not sent twice. */
const isExpiring = (token: string) => {
  const receivedAt = Number(localStorage.getItem(RECEIVED_AT_KEY));
  if (!receivedAt) return false;
  try {
    const { exp, iat } = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as { exp: number; iat: number };
    return Date.now() - receivedAt > (exp - iat) * 1000 - 20_000;
  } catch {
    return false;
  }
};

/** Only one tab at a time: the server accepts each refresh token once. */
const oneTabAtATime = <T>(work: () => Promise<T>): Promise<T> => (
  navigator.locks ? navigator.locks.request("pgknma-refresh", work) as Promise<T> : work()
);

let refreshing: Promise<void> | null = null;

/** New tokens in place of `used`. Throws when the session is over or the site did not answer. */
const refreshTokens = (used: string): Promise<void> => {
  refreshing ??= oneTabAtATime(async () => {
    if (getAccessToken() !== used) return; // another tab has done it, or the person has signed out, while this one waited
    const refreshToken = getRefreshToken();
    if (!refreshToken) {
      clearAuth(SESSION_ENDED);
      throw new Error(SESSION_ENDED);
    }
    const response = await siteFetch(apiUrl("/api/auth/token/refresh/"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: refreshToken }),
    });
    if (response.status === 400 || response.status === 401 || response.status === 403) {
      clearAuth(SESSION_ENDED);
      throw new Error(SESSION_ENDED);
    }
    // The site is busy or has a problem: the session is still good and is tried again with the next request.
    if (!response.ok) throw new Error("Сайтът не отговори. Опитайте пак след малко.");
    const { access, refresh } = await response.json();
    setTokens(access, refresh || refreshToken);
  }).finally(() => { refreshing = null; });
  return refreshing;
};

export const authFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  const performRequest = (token: string | null) => siteFetch(input, {
    ...init,
    headers: requestHeaders(init, token),
  });

  let token = getAccessToken();
  if (token && isExpiring(token)) {
    await refreshTokens(token);
    token = getAccessToken();
  }
  const response = await performRequest(token);
  if (response.status !== 401 || !token) return response;

  await refreshTokens(token);
  return performRequest(getAccessToken());
};

export const apiRequest = (url: string, options: RequestInit = {}) => authFetch(apiUrl(url), options);
