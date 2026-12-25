import { describe, expect, it } from "vitest";

import { eventCoversDay, eventDates, eventDayKeys, eventHours, isCurrentOrUpcoming } from "./event-dates";

// 24.12.2026 00:00 – 03.01.2027 23:59 in Sofia (UTC+2).
const vacation = { start_datetime: "2026-12-23T22:00:00Z", end_datetime: "2027-01-03T21:59:59Z" };
const allDay = { start_datetime: "2026-12-23T22:00:00Z", end_datetime: null };
const atTen = { start_datetime: "2026-12-24T08:00:00Z", end_datetime: null };

describe("dates and hours in words", () => {
  it("says „Цял ден“ in place of 00:00 – 23:59", () => {
    expect(eventHours(vacation)).toBe("Цял ден");
    expect(eventHours(allDay)).toBe("Цял ден");
    expect(eventHours({ ...atTen, end_datetime: "2026-12-24T10:00:00Z" })).toMatch(/^10:00.* – 12:00/);
  });

  it("writes one date for one day", () => {
    expect(eventDates(allDay)).toBe("24.12.2026 г.");
    expect(eventDates(vacation)).toBe("24.12.2026 г. – 03.01.2027 г.");
  });
});

describe("multi-day events", () => {
  it("covers every day from the first to the last", () => {
    expect(eventCoversDay(vacation, "2026-12-23")).toBe(false);
    expect(eventCoversDay(vacation, "2026-12-24")).toBe(true);
    expect(eventCoversDay(vacation, "2026-12-30")).toBe(true);
    expect(eventCoversDay(vacation, "2027-01-03")).toBe(true);
    expect(eventCoversDay(vacation, "2027-01-04")).toBe(false);
  });

  it("marks each day in the calendar, across the new year", () => {
    const days = eventDayKeys(vacation);
    expect(days).toHaveLength(11);
    expect(days[0]).toBe("2026-12-24");
    expect(days[days.length - 1]).toBe("2027-01-03");
    expect(eventDayKeys(allDay)).toEqual(["2026-12-24"]);
  });

  it("does not loop forever on a mistyped year", () => {
    expect(eventDayKeys({ ...vacation, end_datetime: "2926-01-03T21:59:59Z" })).toHaveLength(366);
  });

  it("stays in the upcoming list until it is over", () => {
    expect(isCurrentOrUpcoming(vacation, Date.parse("2026-12-30T10:00:00Z"))).toBe(true);
    expect(isCurrentOrUpcoming(vacation, Date.parse("2027-01-04T10:00:00Z"))).toBe(false);
  });

  it("keeps an all-day event on its own day and drops a finished timed one", () => {
    expect(isCurrentOrUpcoming(allDay, Date.parse("2026-12-24T15:00:00Z"))).toBe(true);
    expect(isCurrentOrUpcoming(allDay, Date.parse("2026-12-25T15:00:00Z"))).toBe(false);
    expect(isCurrentOrUpcoming(atTen, Date.parse("2026-12-24T15:00:00Z"))).toBe(false);
  });
});
