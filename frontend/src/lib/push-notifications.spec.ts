import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { savePushSubscription } from "@/lib/api";
import { subscribeToPush } from "@/lib/push-notifications";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), savePushSubscription: vi.fn().mockResolvedValue({ subscribed: true }) }));

const phone = (endpoint: string) => ({ endpoint, unsubscribe: vi.fn().mockResolvedValue(true), toJSON: () => ({ endpoint, keys: { p256dh: "p", auth: "a" } }) });
const pushManager = { getSubscription: vi.fn(), subscribe: vi.fn() };

describe("subscribeToPush", () => {
  beforeEach(() => {
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", { permission: "granted", requestPermission: vi.fn().mockResolvedValue("granted") });
    Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: { ready: Promise.resolve({ pushManager }) } });
    pushManager.subscribe.mockReset().mockResolvedValue(phone("https://fcm.googleapis.com/fcm/send/new"));
  });
  afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

  it("makes a new subscription when the old one is over", async () => {
    const old = phone("https://permanently-removed.invalid/fcm/send/old");
    pushManager.getSubscription.mockResolvedValue(old);
    await subscribeToPush("BKey");
    expect(old.unsubscribe).toHaveBeenCalledOnce();
    expect(vi.mocked(savePushSubscription).mock.calls[0][0]).toMatchObject({ endpoint: "https://fcm.googleapis.com/fcm/send/new" });
  });

  it("keeps the one that works", async () => {
    const old = phone("https://jmt17.google.com/fcm/send/old");
    pushManager.getSubscription.mockResolvedValue(old);
    await subscribeToPush("BKey");
    expect(old.unsubscribe).not.toHaveBeenCalled();
    expect(pushManager.subscribe).not.toHaveBeenCalled();
    expect(vi.mocked(savePushSubscription).mock.calls[0][0]).toMatchObject({ endpoint: "https://jmt17.google.com/fcm/send/old" });
  });
});
