import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

import HomeBell from "@/components/bell/HomeBell";
import { SettingsContext } from "@/contexts/settings-context";
import { SiteContentContext } from "@/contexts/site-content-context";
import * as api from "@/lib/api";
import type { SchoolDay } from "@/lib/bell";
import { mergeContent } from "@/lib/site-content";
import Program from "@/pages/Program";

const THURSDAY: SchoolDay = { date: "2027-01-14", off: "", next: "2027-01-15" };
const row = (number: number, thursday: string, friday = "") => ({ Клас: "11Б", Час: String(number), Понеделник: "", Вторник: "", Сряда: "", Четвъртък: thursday, Петък: friday });
const timetable = (day: SchoolDay): api.ProgramScheduleResponse => ({
  classes: ["11Б"], headers: ["Час", "Понеделник", "Вторник", "Сряда", "Четвъртък", "Петък"], days: { "11": day },
  rows: [row(1, "-"), row(2, "Физика", "Химия"), row(3, "История"), row(4, "")],
});

const show = (part: React.ReactNode, { lessons = {}, settings = {} }: { lessons?: Record<string, unknown>; settings?: Partial<api.SiteStatus> } = {}) => {
  const context = { settings: { enable_program_page: true, school_day: THURSDAY, ...settings } as api.SiteStatus, isLoading: false, error: null };
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SettingsContext.Provider value={context}>
        <SiteContentContext.Provider value={{ content: mergeContent({ lessons }), around: [], version: "", refresh: async () => undefined }}>
          <MemoryRouter>{part}</MemoryRouter>
        </SiteContentContext.Provider>
      </SettingsContext.Provider>
    </QueryClientProvider>,
  );
};
const inSchool = (clock: string, day = THURSDAY.date) => vi.setSystemTime(new Date(`${day}T${clock}:00+02:00`));
const bell = async (day = THURSDAY, lessons = {}) => {
  vi.spyOn(api, "getProgramSchedule").mockResolvedValue(timetable(day));
  show(<Program />, { lessons });
  return (await screen.findByRole("region", { name: "Звънецът" })).textContent;
};

beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); localStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

describe("the bell of a class", () => {
  it("counts to the bell and says what the class has now", async () => {
    inSchool("09:33");
    expect(await bell()).toContain("До звънеца остават 7 минути2. час: Физика, до 09:40");
    const now = document.querySelectorAll("[aria-current=time]");
    expect([...now].map(({ textContent }) => textContent)).toEqual([expect.stringContaining("Физика"), "Физика"]); // the phone and the table
    expect(screen.getAllByText("08:55 – 09:40")).toHaveLength(2);
  });

  it("knows the breaks and when this class starts and finishes", async () => {
    inSchool("08:10");
    expect(await bell()).toContain("Часовете почват след 45 минути2. час: Физика, от 08:55"); // its first lesson is empty
    cleanup();
    inSchool("09:49");
    expect(await bell()).toContain("Междучасие, 3. час почва след 1 минутаИстория, от 09:50");
    cleanup();
    inSchool("10:35");
    expect(await bell()).toBe("Часовете за днес свършихаУтре има часове от 08:55.");
  });

  it("says why there are no lessons and when they start again", async () => {
    inSchool("10:00", "2026-12-29");
    expect(await bell({ date: "2026-12-29", off: "Коледна ваканция", next: "2027-01-08" })).toBe("Днес няма часовеКоледна ваканция. Следващият учебен ден е петък, 8 януари, от 08:55.");
  });

  it("uses the shortened lessons on their day", async () => {
    inSchool("08:40");
    const short = [{ start: "08:00", end: "08:30" }, { start: "08:35", end: "09:05" }];
    expect(await bell(THURSDAY, { short, short_days: [{ day: THURSDAY.date, until: "" }] })).toContain("До звънеца остават 25 минути2. час: Физика, до 09:05Днес часовете са намалени.");
  });

  it("does not break the page before there is a timetable", async () => {
    vi.spyOn(api, "getProgramSchedule").mockResolvedValue({ classes: [], rows: [] } as unknown as api.ProgramScheduleResponse);
    show(<Program />);
    expect(await screen.findByText("Няма програма за избрания клас.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Звънецът" })).toBeNull();
  });

  it("has no accessibility problems", async () => {
    inSchool("09:33");
    vi.spyOn(api, "getProgramSchedule").mockResolvedValue(timetable(THURSDAY));
    const { container } = show(<Program />);
    await screen.findByRole("region", { name: "Звънецът" });
    vi.useRealTimers();
    expect((await axe(container)).violations).toEqual([]);
  });
});

describe("the bell on the home page", () => {
  const line = (options?: Parameters<typeof show>[1]) => { const { container } = show(<HomeBell />, options); const text = container.textContent; cleanup(); return text; };

  it("is there only while the school works", () => {
    const seen = ["07:29", "07:30", "08:01", "08:50", "14:29", "14:30"].map((clock) => { inSchool(clock); return line(); });
    expect(seen).toEqual(["", "Часовете почват след 30 мин", "1. час, до звънеца 44 мин", "2. час почва след 5 мин", "7. час, до звънеца 1 мин", ""]);
  });

  it("is not there on a day off, for yesterday's answer, or when it is switched off", () => {
    inSchool("09:00");
    expect(line()).not.toBe("");
    for (const options of [
      { settings: { school_day: { ...THURSDAY, off: "Неучебен ден" } } }, { settings: { school_day: { ...THURSDAY, date: "2027-01-13" } } }, { settings: { school_day: undefined } },
      { settings: { enable_program_page: false } }, { lessons: { on_home: false } },
    ]) expect(line(options)).toBe("");
  });

  it("goes on by itself when the minute changes", () => {
    vi.useFakeTimers();
    inSchool("08:44");
    const { container } = show(<HomeBell />);
    expect(container.textContent).toBe("1. час, до звънеца 1 мин");
    act(() => { vi.advanceTimersByTime(60_100); });
    expect(container.textContent).toBe("2. час почва след 10 мин");
  });
});
