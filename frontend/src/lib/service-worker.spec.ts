import { describe, expect, it, vi } from "vitest";

import code from "../../public/sw.js?raw";

/** Node accepts only whole addresses, a worker also "/favicon.ico". */
class SiteRequest extends Request {
  constructor(input: RequestInfo, init?: RequestInit) {
    super(typeof input === "string" ? new URL(input, "https://pgknma.space") : input, init);
  }
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

/** Runs public/sw.js in a fake worker with this network. */
const startWorker = (network: (request: Request) => Promise<Response>) => {
  const listeners: Record<string, (event: unknown) => void> = {};
  const self = {
    location: new URL("https://pgknma.space/sw.js"),
    addEventListener: (type: string, listener: (event: unknown) => void) => { listeners[type] = listener; },
  };
  const caches = { match: async () => undefined, open: async () => ({ put: async () => undefined }) };
  // Kept, as a browser does: a request that nobody holds is forgotten when Node cleans its memory, and then it cannot be stopped.
  const requests: Request[] = [];
  const fetch = vi.fn((input: Request | string, init?: RequestInit) => {
    const request = new SiteRequest(input, init);
    requests.push(request);
    return network(request);
  });
  new Function("self", "caches", "fetch", "navigator", "Request", code)(self, caches, fetch, { onLine: true }, SiteRequest);

  const ask = (path: string, init?: RequestInit) => {
    const request = new Request(`https://pgknma.space${path}`, init);
    let answer: Promise<Response> | undefined;
    listeners.fetch({ request, respondWith: (response: Promise<Response>) => { answer = Promise.resolve(response); } });
    return answer ?? fetch(request);
  };
  return { ask };
};

/** Cloudflare's fault: what is sent at once on a new connection arrives, the next use closes it. */
const droppingNetwork = () => {
  const sent: string[] = [];
  let connection: "new" | "open" | "used" = "used";
  const network = async (request: Request) => {
    if (connection === "used") {
      await settle();
      connection = "new";
      throw new TypeError("Failed to fetch");
    }
    if (connection === "new") {
      connection = "open";
      setTimeout(() => { connection = "used"; }, 1);
    }
    sent.push(`${request.method} ${new URL(request.url).pathname}`);
    await settle();
    return new Response("text");
  };
  return { network, sent };
};

describe("service worker on a connection that drops", () => {
  it("asks again until every file arrives", async () => {
    const { ask } = startWorker(droppingNetwork().network);
    const files = await Promise.all(Array.from({ length: 12 }, (_, index) => ask(`/assets/${index}.js`)));
    expect(files.map((file) => file.status)).toEqual(Array(12).fill(200));

    // The same connection a second time.
    expect((await ask("/api/posts/")).status).toBe(200);
  });

  it("sends a comment only once", async () => {
    const { network, sent } = droppingNetwork();
    const { ask } = startWorker(network);
    await ask("/assets/a.js");
    expect((await ask("/api/comments/", { method: "POST", body: "text" })).status).toBe(200);
    expect(sent.filter((request) => request.startsWith("POST"))).toEqual(["POST /api/comments/"]);
  });

  it("stops waiting for files whose connection has closed", async () => {
    let asked = 0;
    const { ask } = startWorker((request) => {
      asked += 1;
      if (asked > 3) return Promise.resolve(new Response("text"));
      if (asked === 3) return Promise.reject(new TypeError("Failed to fetch"));
      return new Promise((_, reject) => request.signal.addEventListener("abort", () => reject(new TypeError("Aborted"))));
    });
    const started = Date.now();
    const files = await Promise.all(["a", "b", "c"].map((name) => ask(`/assets/${name}.js`)));
    expect(files.map((file) => file.status)).toEqual([200, 200, 200]);
    expect(Date.now() - started).toBeLessThan(1500);
  });

  it("does not let Cloudflare's own scripts close the connection", async () => {
    let asked = 0;
    const { ask } = startWorker(async (request) => {
      if (!request.url.includes("/cdn-cgi/")) return new Response("text");
      asked += 1;
      throw new TypeError("Failed to fetch");
    });
    // Even when it is asked for before we know that the connection drops.
    expect((await ask("/cdn-cgi/challenge-platform/scripts/main.js")).status).toBe(204);
    expect((await ask("/assets/a.js")).status).toBe(200);
    expect(asked).toBe(1);
  });

  it("does not wait forever for an answer", async () => {
    vi.useFakeTimers();
    try {
      let asked = 0;
      const { ask } = startWorker((request) => {
        asked += 1;
        if (asked > 1) return Promise.resolve(new Response("text"));
        return new Promise((_, reject) => request.signal.addEventListener("abort", () => reject(new TypeError("Aborted"))));
      });
      const file = ask("/assets/a.js");
      await vi.advanceTimersByTimeAsync(4000);
      expect((await file).status).toBe(200);
      expect(asked).toBeGreaterThan(1);
    } finally {
      vi.useRealTimers();
    }
  });
});
