import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getEvents, type Event } from "@/lib/api";
import { googleCalendarUrl } from "@/lib/event-dates";
import SchoolCalendar from "@/pages/SchoolCalendar";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), getEvents: vi.fn() }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => ({ isAuthenticated: false, user: null }) }));

const event = (id: number, title: string, start: string, more: Partial<Event> = {}): Event => ({
  id, title, start_datetime: start, end_datetime: null, location: "Актова зала", category: "Other", description: "Елате", attendees_text: "Всички", published: true, created_at: start, cancelled: false, post: null, ...more,
});
const events = [
  event(1, "Турнир по шах", "2099-01-12T16:00:00Z"),
  event(2, "Концерт", "2099-02-12T16:00:00Z", { cancelled: true }),
  event(3, "Бал", "2020-05-24T16:00:00Z", { post: { id: 94, title: "Как мина балът" } }),
];

const Address = () => {
  const navigate = useNavigate();
  return <><output aria-label="адрес">{useLocation().search}</output><button onClick={() => void navigate(-1)}>Назад</button></>;
};
const show = (route = "/events") => renderWithProviders(<><SchoolCalendar /><Address /></>, { route });
const address = () => screen.getByLabelText("адрес").textContent;

describe("the school calendar", () => {
  beforeEach(() => { vi.mocked(getEvents).mockReset().mockResolvedValue(events); });

  it("gives an opened event its own address, and „Назад“ closes it", async () => {
    show();
    await userEvent.click(await screen.findByRole("button", { name: /Турнир по шах/ }));
    const window = await screen.findByRole("dialog", { name: "Турнир по шах" });
    expect(address()).toBe("?event=1");
    expect(within(window).getByRole("button", { name: "Споделете" })).toBeInTheDocument();
    await userEvent.click(within(window).getByRole("button", { name: "Добавете в календара" }));
    expect(await screen.findByRole("menuitem", { name: "iPhone, Outlook и други" })).toHaveAttribute("href", expect.stringMatching(/\/api\/events\/1\/calendar\.ics$/));
    screen.getByText("Назад").click(); // the page behind is hidden from the roles while the window is open
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(address()).toBe("");
  });

  it("opens a shared event, and closing it stays in the calendar", async () => {
    show("/events?event=3");
    const window = await screen.findByRole("dialog", { name: "Бал" });
    expect(within(window).getByRole("link", { name: "Вижте как мина" })).toHaveAttribute("href", "/post/94");
    expect(within(window).queryByRole("button", { name: "Добавете в календара" })).toBeNull(); // it is over
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(address()).toBe("");
    expect(screen.getByRole("heading", { name: /24 май/i })).toBeInTheDocument();
  });

  it("says that an event is cancelled", async () => {
    show();
    const card = await screen.findByRole("button", { name: /Концерт/ });
    expect(card).toHaveTextContent("Отменено");
    await userEvent.click(card);
    const window = await screen.findByRole("dialog", { name: "Концерт" });
    expect(window).toHaveTextContent("няма да се проведе");
    expect(within(window).queryByRole("button", { name: "Добавете в календара" })).toBeNull();
  });
});

describe("the whole calendar", () => {
  const feed = "localhost:3000/api/events/calendar.ics";
  const openWays = async () => {
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Добавете целия календар" }));
    return screen.findByRole("dialog", { name: "Училищният календар при вас" });
  };

  beforeEach(() => { vi.mocked(getEvents).mockReset().mockResolvedValue(events); });
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it("goes to Google from a computer, and its address can be copied", async () => {
    const user = userEvent.setup();
    const window = await openWays();
    expect(within(window).queryByRole("link", { name: "Абонирайте се" })).toBeNull(); // it is not a Mac
    const google = new URL(within(window).getByRole<HTMLAnchorElement>("link", { name: "Отворете Google" }).href);
    expect([google.host, google.searchParams.get("cid")]).toEqual(["www.google.com", `webcal://${feed}`]);
    await user.click(within(window).getByRole("button", { name: "Копирайте адреса" }));
    expect(await navigator.clipboard.readText()).toBe(`http://${feed}`);
    screen.getByText("Назад").click();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("does not send a phone to Google, where it would not work", async () => {
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (Linux; Android 16) Mobile");
    const window = await openWays();
    expect(within(window).queryByRole("link")).toBeNull();
    expect(window).toHaveTextContent("Google го позволява само от компютър.");
  });

  it("asks an iPhone whether to subscribe, and shows that first", async () => {
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (iPhone; CPU iPhone OS 20_1 like Mac OS X)");
    const window = await openWays();
    expect(within(window).getByRole("link", { name: "Абонирайте се" })).toHaveAttribute("href", `webcal://${feed}`);
    expect(within(window).getAllByRole("heading", { level: 3 }).map((name) => name.textContent)).toEqual(["iPhone, iPad и Mac", "Google Календар", "Outlook и други"]);
  });
});

describe("the link for Google Calendar", () => {
  const dates = (more: Partial<Event>) => new URL(googleCalendarUrl(event(1, "Т", "2027-01-12T16:00:00Z", more), "", "https://x")).searchParams.get("dates");

  it("has an hour for an event without an end and whole days with the day after the last", () => {
    expect(dates({})).toBe("20270112T160000Z/20270112T170000Z");
    expect(dates({ end_datetime: "2027-01-12T18:30:00Z" })).toBe("20270112T160000Z/20270112T183000Z");
    expect(dates({ start_datetime: "2027-01-22T22:00:00Z" })).toBe("20270123/20270124");
    expect(dates({ start_datetime: "2027-01-22T22:00:00Z", end_datetime: "2027-01-31T21:59:00Z" })).toBe("20270123/20270201");
  });
});
