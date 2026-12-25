const ACCESS_TOKEN_KEY = "accessToken";
const REFRESH_TOKEN_KEY = "refreshToken";

let isRefreshing = false;

interface QueueItem {
  resolve: () => void;
  reject: (reason?: unknown) => void;
}

let failedQueue: QueueItem[] = [];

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
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem("user");
  window.dispatchEvent(new CustomEvent("auth:session-ended", {
    detail: { message },
  }));
};

const processQueue = (error?: unknown) => {
  failedQueue.forEach(({ resolve, reject }) => (error ? reject(error) : resolve()));
  failedQueue = [];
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

export const authFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  const performRequest = (token: string | null) => siteFetch(input, {
    ...init,
    headers: requestHeaders(init, token),
  });

  const token = getAccessToken();
  let response = await performRequest(token);

  if (response.status !== 401 || !token) return response;

  if (isRefreshing) {
    await new Promise<void>((resolve, reject) => failedQueue.push({ resolve, reject }));
    return performRequest(getAccessToken());
  }

  isRefreshing = true;
  try {
    const refreshToken = getRefreshToken();
    if (!refreshToken) throw new Error("Сесията изтече. Влезте отново.");

    const refreshResponse = await siteFetch(apiUrl("/api/auth/token/refresh/"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: refreshToken }),
    });
    if (!refreshResponse.ok) {
      const message = "Сесията изтече или е прекратена от друго устройство. Влезте отново.";
      clearAuth(message);
      throw new Error(message);
    }

    const { access, refresh } = await refreshResponse.json();
    setTokens(access, refresh || refreshToken);
    processQueue();
    response = await performRequest(access);
    return response;
  } catch (error) {
    processQueue(error);
    throw error;
  } finally {
    isRefreshing = false;
  }
};

export const apiRequest = (url: string, options: RequestInit = {}) => authFetch(apiUrl(url), options);
