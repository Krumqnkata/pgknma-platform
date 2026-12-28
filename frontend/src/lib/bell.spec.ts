import { describe, expect, it } from "vitest";

import { bellAt, clockOf, lessonsOn, minutesInWords, siteMinutes } from "./bell";
import { DEFAULT_CONTENT } from "./site-content";

const usual = DEFAULT_CONTENT.lessons;
const at = (clock: string, seconds = 0) => Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3)) + seconds / 60;
const short = [{ start: "08:00", end: "08:30" }, { start: "08:35", end: "09:05" }];

describe("the bell", () => {
  const { lessons } = lessonsOn(usual, "2027-01-14");
  const now = (clock: string, seconds?: number) => {
    const bell = bellAt(lessons, at(clock, seconds));
    return bell.now === "over" ? "over" : `${bell.now} ${bell.lesson.number} ${bell.left}`;
  };

  it("counts to the end of a lesson and to the start of the next one", () => {
    expect(now("07:00")).toBe("before 1 60");
    expect(now("08:00")).toBe("lesson 1 45");
    expect(now("08:44")).toBe("lesson 1 1");
    expect(now("08:44", 59)).toBe("lesson 1 1"); // never „0 минути“ before it rings
    expect(now("08:45")).toBe("break 2 10");
    expect(now("11:30")).toBe("break 5 30");
    expect(now("14:29")).toBe("lesson 7 1");
    expect(now("14:30")).toBe("over");
    expect(bellAt([], at("10:00"))).toEqual({ now: "over" });
  });

  it("uses the shortened times only on their days", () => {
    const kept = { ...usual, short, short_days: [{ day: "2027-02-05", until: "" }, { day: "2027-06-14", until: "2027-06-16" }] };
    const isShort = (day: string) => lessonsOn(kept, day).isShort;
    expect(["2027-02-04", "2027-02-05", "2027-02-06", "2027-06-14", "2027-06-15", "2027-06-16", "2027-06-17"].map(isShort)).toEqual([false, true, false, true, true, true, false]);
    expect(lessonsOn(kept, "2027-02-05").lessons.map(({ number, end }) => `${number} ${clockOf(end)}`)).toEqual(["1 08:30", "2 09:05"]);
    expect(lessonsOn({ ...kept, short: [] }, "2027-02-05").lessons).toHaveLength(7);
  });

  it("leaves out a lesson that is still being typed and keeps the numbers of the others", () => {
    const typed = [{ start: "08:00", end: "08:45" }, { start: "", end: "" }, { start: "09:50", end: "10:35" }];
    expect(lessonsOn({ ...usual, times: typed }, "2027-01-14").lessons.map(({ number }) => number)).toEqual([1, 3]);
  });

  it("is on the time of the school, in winter and in summer", () => {
    expect(siteMinutes(new Date("2027-01-14T06:30:30Z"))).toBe(at("08:30", 30));
    expect(siteMinutes(new Date("2027-05-14T05:30:00Z"))).toBe(at("08:30"));
    expect(siteMinutes(new Date("2027-01-14T22:00:00Z"))).toBe(0);
  });

  it("says one minute in its own way", () => expect([1, 2, 45].map(minutesInWords)).toEqual(["1 минута", "2 минути", "45 минути"]));
});
