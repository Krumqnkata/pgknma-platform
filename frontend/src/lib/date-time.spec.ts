import { describe, expect, it } from "vitest";

import { shortMonth, formatSiteDateTime, siteDateKey, siteTimeAgo } from "./date-time";

describe("shortMonth", () => {
  it("is a word and follows the clock of the school", () => {
    expect(shortMonth("2026-12-31T22:30:00Z")).toBe("яну");
    expect(shortMonth("2026-12-24T10:00:00Z")).toBe("дек");
  });
});

describe("siteTimeAgo", () => {
  const now = new Date("2026-12-26T10:00:00Z"); // 12:00 in Sofia
  it.each([
    ["2026-12-26T09:59:50Z", "преди 1 минута"],
    ["2026-12-26T09:20:00Z", "преди 40 минути"],
    ["2026-12-26T06:10:00Z", "преди 3 часа"],
    ["2026-12-25T21:30:00Z", "вчера"], // 23:30 in Sofia
    ["2026-12-25T22:30:00Z", "преди 11 часа"], // half an hour after midnight in Sofia
    ["2026-12-21T10:00:00Z", "преди 5 дни"],
    ["2026-12-14T10:00:00Z", "14 декември"],
    ["2025-11-26T10:00:00Z", "26 ноември 2025 г."],
    ["", ""],
  ])("%s is „%s“", (moment, words) => expect(siteTimeAgo(moment, now)).toBe(words));
});

describe("Bulgarian site time", () => {
  it("uses winter daylight offset", () => {
    expect(formatSiteDateTime("2026-01-15T12:00:00Z")).toContain("14:00");
  });

  it("uses summer daylight offset", () => {
    expect(formatSiteDateTime("2026-08-15T12:00:00Z")).toContain("15:00");
  });

  it("builds calendar keys in Europe/Sofia", () => {
    expect(siteDateKey("2026-08-31T21:30:00Z")).toBe("2026-09-01");
  });
});
