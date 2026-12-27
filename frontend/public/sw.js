// Change the number together with WORKER in index.html.
const CACHE_NAME = "pgknma-cache-v8";
const STATIC_ASSETS = [
  "/",
  "/index.html",
  "/favicon.ico",
  "/icon-192.png",
  "/logo-light.png",
  "/logo-dark.png"
];

const PUBLIC_API_PATHS = [
  /^\/api\/posts\/(?:\d+\/?)?$/,
  /^\/api\/events\/?$/,
  /^\/api\/program\/?$/,
  /^\/api\/changelog\/?$/,
  /^\/api\/terms-of-service\/?$/,
  /^\/api\/privacy-policy\/?$/,
  /^\/api\/site-status\/?$/
];

const offlineJson = () => new Response(JSON.stringify({ detail: "Няма връзка със сайта. Проверете интернета и опитайте пак." }), {
  status: 503,
  headers: { "Content-Type": "application/json" }
});

const offlinePage = () => new Response(
  `<!doctype html><html lang="bg"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Няма интернет | ПГКНМА Блог</title>
<style>:root{color-scheme:light dark}body{min-height:90vh;display:grid;place-items:center;margin:0;padding:1.5rem;font:1rem/1.6 system-ui,sans-serif;text-align:center}a{color:inherit;font-weight:600}</style>
<main><h1>Няма интернет</h1><p>Проверете връзката и опитайте пак.</p><p><a href="">Опитай пак</a></p></main></html>`,
  { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }
);

/*
 * Some antivirus programs on Windows open the encrypted connection of the browser to look through it. ESET does so in
 * Chrome and Edge, and does not tell the browser that Cloudflare's servers remember no headers (HTTP/2, "header table
 * size 0"). So Cloudflare closes the connection when it is used again, together with everything still coming through it,
 * or the files just never come. Found in December 2026: the same browser without the antivirus loses nothing.
 *
 * What is asked for at the same moment on a new connection does arrive: 8 files always, of 10 and more every second time
 * none. So once a request fails, files are loaded in rounds: a small group, then what failed or came meanwhile. When two
 * groups in a row come whole, the connection is healthy, and everything goes together again.
 */
const SMALL_GROUP = 6;
const RETRY_DELAYS = [0, 50, 200, 500, 1000];
const MAX_TRIES = 8;
// No new data for so long means that nothing more will come; longer with each try.
const SILENCE = 3000;
const SILENCE_WHEN_DROPPING = 900;
const LONGER_WITH_EACH_TRY = 300;
const LONGEST_TURN = 2500;
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let connectionDrops; // undefined until we know

/** Use the connection twice. If it drops, the next request gets a new one. */
const checkConnection = async () => {
  try {
    for (let use = 0; use < 2; use += 1) {
      await loadOnce(new Request("/favicon.ico", { method: "HEAD", cache: "no-store" }));
    }
    if (connectionDrops === undefined) connectionDrops = false; // no proof: these pass sometimes where many files do not
  } catch {
    connectionDrops = true;
  }
};

let turn = Promise.resolve();
const inTurn = (task) => {
  const result = turn.then(task);
  turn = turn.then(() => Promise.race([result.catch(() => undefined), pause(LONGEST_TURN)]));
  return result;
};

/** The answers that Django prepares can be slow; we doubt them only on a connection that drops. */
const longestSilence = (request, tries) => {
  if (/^\/(api|admin)\//.test(new URL(request.url).pathname)) return connectionDrops ? SILENCE * tries : 0;
  return connectionDrops ? SILENCE_WHEN_DROPPING + LONGER_WITH_EACH_TRY * (tries - 1) : SILENCE;
};

/** When one request fails, its connection is closed: what else was coming through it will not arrive. */
const loading = new Set();
const stopTheRest = () => {
  const others = [...loading].map((file) => ({ file, pieces: file.pieces }));
  setTimeout(() => others.forEach(({ file, pieces }) => { if (loading.has(file) && file.pieces === pieces) file.stop(); }), 200);
};

const loadOnce = async (request, tries = 1) => {
  const silence = longestSilence(request, tries);
  const controller = new AbortController();
  const stop = () => controller.abort();
  request.signal.addEventListener("abort", stop);

  const file = { stop, pieces: 0 };
  loading.add(file);
  let timer;
  const waitForData = () => {
    file.pieces += 1;
    clearTimeout(timer);
    if (silence) timer = setTimeout(stop, silence);
  };
  waitForData();
  try {
    let stoppable = request;
    try {
      stoppable = new Request(request, { signal: controller.signal });
    } catch {
      // Older browsers do not allow it for opening a page; then we just cannot stop waiting.
    }
    const response = await fetch(stoppable);
    // Read to the end: the connection can also close in the middle of a file.
    if (response.body && !response.headers.has("Content-Disposition")) {
      const reader = response.clone().body.getReader();
      do waitForData(); while (!(await reader.read()).done);
    }
    return response;
  } catch (error) {
    if (!controller.signal.aborted) stopTheRest();
    throw error;
  } finally {
    loading.delete(file);
    clearTimeout(timer);
  }
};

let waiting = [];
let roundPlanned = false;
let failedRounds = 0;
let largestGroup = SMALL_GROUP;
let lastCame = false;

const learnFrom = (files, came) => {
  const isHealthy = came && lastCame; // a connection that drops never carries two groups
  largestGroup = isHealthy ? Infinity : SMALL_GROUP;
  if (!came) connectionDrops = true;
  else if (isHealthy && files > SMALL_GROUP) connectionDrops = false;
  lastCame = came;
};

const planRound = async (delay = 0) => {
  if (roundPlanned) return;
  roundPlanned = true;
  await pause(delay);
  await inTurn(async () => {
    // Pictures wait until the page itself is here.
    const pictures = waiting.filter(({ request }) => request.destination === "image");
    const next = pictures.length < waiting.length ? waiting.filter((file) => !pictures.includes(file)) : pictures;
    const round = next.slice(0, largestGroup);
    waiting = waiting.filter((file) => !round.includes(file));
    roundPlanned = false;
    const arrived = await Promise.all(round.map(async (file) => {
      try {
        file.resolve(await loadOnce(file.request, file.tries));
        return true;
      } catch (error) {
        if (file.request.signal.aborted || file.tries === MAX_TRIES) file.reject(error);
        else waiting.unshift({ ...file, tries: file.tries + 1 });
        return file.request.signal.aborted; // the page does not want it any more
      }
    }));

    learnFrom(round.length, !arrived.includes(false));
    failedRounds = arrived.includes(true) ? 0 : failedRounds + 1;
    if (!navigator.onLine || failedRounds > RETRY_DELAYS.length) {
      waiting.splice(0).forEach(({ reject }) => reject(new TypeError("Failed to fetch")));
      failedRounds = 0;
    }
  });
  if (waiting.length) planRound(RETRY_DELAYS[Math.max(0, failedRounds - 1)]);
};

const load = async (request) => {
  if (!connectionDrops) {
    try {
      return await loadOnce(request);
    } catch (error) {
      if (request.signal.aborted || !navigator.onLine) throw error;
      learnFrom(1, false);
    }
  }
  return new Promise((resolve, reject) => {
    waiting.push({ request, resolve, reject, tries: 1 });
    planRound();
  });
};

/** Comments and votes must not be sent twice, and a video is too long for a round. */
const sendOnce = async (request) => {
  // Counting the visit is not urgent.
  for (let wait = 0; wait < 20 && waiting.length && request.url.includes("/api/analytics/"); wait += 1) await pause(500);
  return inTurn(() => sendNow(request));
};

const sendNow = async (request) => {
  if (connectionDrops !== false) await checkConnection();
  const response = await fetch(request);
  if (response.body && request.method !== "GET") await response.clone().arrayBuffer();
  return response;
};

const isPage = (response) => (response.headers.get("Content-Type") || "").includes("text/html");

/** The admin, the valentines and the files are not the site: their pages must not become its offline page. */
const isSitePage = (url) => !/^\/(admin|api|valentines|files|static|hqs)(\/|$)/.test(url.pathname);

const cacheCompleteResponse = async (request, response) => {
  const cacheControl = response.headers.get("Cache-Control") || "";
  if (response.status !== 200 || cacheControl.includes("no-store")) return;

  try {
    const cache = await caches.open(CACHE_NAME);
    await cache.put(request, response.clone());
  } catch (error) {
    // A cache quota/write error must never replace a valid network response.
    console.warn("[Service Worker] Response could not be cached:", error);
  }
};

self.addEventListener("install", (event) => {
  // The files for offline use come later (SAVE_OFFLINE_FILES), so that the page does not wait for them.
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))))
      .then(() => self.clients.claim())
  );
});

/** The same answer for everybody, signed in or not, so it is kept without the person who asked. */
const networkFirstPublicApi = async (request) => {
  try {
    const response = await load(request);
    await cacheCompleteResponse(request.url, response);
    return response;
  } catch {
    return (await caches.match(request.url, { ignoreVary: true })) || offlineJson();
  }
};

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // The site does not need Cloudflare's own scripts, and on a connection that drops each of them closes it for our
  // files. So they are asked for at most once and never together with our files again.
  if (request.method === "GET" && url.pathname.startsWith("/cdn-cgi/")) {
    const nothing = () => new Response(null, { status: 204 });
    event.respondWith(connectionDrops ? nothing() : fetch(request).catch(nothing));
    return;
  }

  if (request.method !== "GET") {
    if (connectionDrops !== false) event.respondWith(sendOnce(request));
    return;
  }

  // CacheStorage cannot store HTTP 206 responses. Media elements use Range
  // requests, so let the browser stream them directly from the web server.
  if (
    request.headers.has("range")
    || request.destination === "video"
    || request.destination === "audio"
  ) {
    if (connectionDrops) event.respondWith(sendOnce(request));
    return;
  }

  if (url.pathname.startsWith("/api/")) {
    // Searches are not kept for offline use: every typed word would be one more copy.
    const isPublicCacheable = !url.searchParams.has("search")
      && PUBLIC_API_PATHS.some((pattern) => pattern.test(url.pathname));
    event.respondWith(
      isPublicCacheable
        ? networkFirstPublicApi(request)
        : load(request).catch(offlineJson)
    );
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      load(request)
        .then(async (response) => {
          if (isPage(response) && isSitePage(url)) await cacheCompleteResponse("/index.html", response);
          return response;
        })
        .catch(async () => (
          (isSitePage(url) && ((await caches.match("/index.html")) || (await caches.match("/"))))
          || offlinePage()
        ))
    );
    return;
  }

  // Photos stay in the ordinary memory of the browser, which cleans itself. Ours would only grow.
  if (url.pathname.startsWith("/files/")) {
    event.respondWith(load(request));
    return;
  }

  // Names in /assets/ change with the content, so a saved copy is never old.
  const neverChanges = url.pathname.startsWith("/assets/");
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached && neverChanges) return cached;
      const fromNetwork = load(request)
        .then(async (response) => {
          // A missing file is answered with the home page; that must not be saved as the file.
          if (!(neverChanges && isPage(response))) await cacheCompleteResponse(request, response);
          return response;
        })
        .catch(() => cached || new Response("", { status: 503 }));
      return cached || fromNetwork;
    })
  );
});

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : "Имате ново известие." };
  }

  event.waitUntil(self.registration.showNotification(data.title || "ПГКНМА Блог", {
    body: data.body || "Имате ново известие.",
    icon: data.icon || "/icon-192.png",
    badge: data.badge || "/icon-192.png",
    tag: data.tag || "pgknma-notification",
    data: { url: data.url || "/" }
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const requestedUrl = new URL(event.notification.data?.url || "/", self.location.origin);
  const targetUrl = requestedUrl.origin === self.location.origin ? requestedUrl.href : self.location.origin;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      // An open page may hold something half-written, so only the same page is shown again.
      const same = clients.find((client) => client.url === targetUrl);
      if (same && "focus" in same) return same.focus();
      return self.clients.openWindow ? self.clients.openWindow(targetUrl) : undefined;
    })
  );
});

const saveOfflineFiles = async () => {
  const cache = await caches.open(CACHE_NAME);
  for (const path of STATIC_ASSETS) {
    if (!(await cache.match(path))) await cacheCompleteResponse(path, await load(new Request(path)));
  }
};

self.addEventListener("message", (event) => {
  if (event.origin && event.origin !== self.location.origin) return;
  if (event.data?.type === "SKIP_WAITING") self.skipWaiting();
  if (event.data?.type === "SAVE_OFFLINE_FILES") event.waitUntil(saveOfflineFiles().catch(() => undefined));
});
