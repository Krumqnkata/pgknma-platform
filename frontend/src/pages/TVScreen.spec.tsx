import { act, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SettingsContext, type SettingsContextValue } from "@/contexts/settings-context";
import { SiteContentContext } from "@/contexts/site-content-context";
import * as api from "@/lib/api";
import { DEFAULT_CONTENT, type SiteContent } from "@/lib/site-content";
import TVScreen from "@/pages/TVScreen";

vi.mock("@/lib/api", async (original) => ({
  ...await original<typeof import("@/lib/api")>(),
  getApprovedSongs: vi.fn(async () => []), getMemes: vi.fn(async () => []), getMemeWinner: vi.fn(async () => null),
  getPollStatistics: vi.fn(async () => ({ leaderboard: [] })), getEvents: vi.fn(async () => []),
}));

const show = (tv: Partial<SiteContent["tv"]>, settings: Partial<api.SiteStatus> = {}) => render(
  <QueryClientProvider client={new QueryClient()}>
    <SettingsContext.Provider value={{ settings, isLoading: false, error: null } as unknown as SettingsContextValue}>
      <SiteContentContext.Provider value={{ content: { ...DEFAULT_CONTENT, tv: { ...DEFAULT_CONTENT.tv, ...tv } }, around: [], version: "", refresh: async () => undefined }}>
        <TVScreen />
      </SiteContentContext.Provider>
    </SettingsContext.Provider>
  </QueryClientProvider>,
);
const title = () => screen.getByRole("heading", { level: 2 }).textContent;
const wait = (seconds: number) => act(async () => { await vi.advanceTimersByTimeAsync(seconds * 1000); });

describe("TVScreen", () => {
  beforeEach(() => { vi.useFakeTimers(); localStorage.clear(); });
  afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); });

  it("follows the order, the time and the texts from the admin", async () => {
    show({
      seconds: 10, events_title: "Какво предстои",
      sections: [{ key: "events", visible: true }, { key: "memes", visible: false }, { key: "songs", visible: true }, { key: "poll", visible: false }],
    });
    await wait(1);
    expect(title()).toBe("Какво предстои");
    await wait(10);
    expect(title()).toBe(DEFAULT_CONTENT.tv.songs_title);
    await wait(10);
    expect(title()).toBe("Какво предстои");
    expect(api.getMemes).not.toHaveBeenCalled(); // nobody sees them
  });

  it("leaves out what is switched off in the settings", async () => {
    show({}, { enable_bell_suggestions: false, enable_meme_of_the_week: false, enable_weekly_poll: false });
    await wait(1);
    expect(title()).toBe(DEFAULT_CONTENT.tv.events_title);
    await wait(60);
    expect(title()).toBe(DEFAULT_CONTENT.tv.events_title);
  });
});
