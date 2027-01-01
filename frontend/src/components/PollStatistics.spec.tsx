import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PollStatistics } from "@/components/PollStatistics";
import { getPollStatistics, type PollStatistics as Statistics } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), getPollStatistics: vi.fn() }));
const auth = vi.hoisted(() => ({ isAuthenticated: false, isLoading: false, user: null as { id: number; username: string } | null }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));

const week = (id: number, answers: number, right: number | null, more: Partial<Statistics["weeks"][number]> = {}) => ({
  id, title: `Въпрос ${id}`, start_date: `2026-12-0${id}T08:00:00Z`, end_date: `2026-12-0${id + 1}T08:00:00Z`, answers, right_answers: right, ...more,
});
const numbers: Statistics = {
  total_participants: 40, total_answers: 120, correct_answers: 90,
  leaderboard: [
    { id: 1, username: "ani", correct_answers: 6, answers: 7, avatar_url: null, public_profile: true, site_role: null },
    { id: 2, username: "boris", correct_answers: 5, answers: 7, avatar_url: null, public_profile: false, site_role: null },
  ],
  weeks: [week(1, 30, 27), week(2, 40, 10), week(3, 12, null, { title: "Отвореният въпрос" })],
  hardest: { id: 2, title: "Въпрос 2", answers: 40, right_answers: 10 },
  easiest: { id: 1, title: "Въпрос 1", answers: 30, right_answers: 27 },
  me: null,
};

describe("the statistics of the weekly poll", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Object.assign(auth, { isAuthenticated: false, user: null });
    vi.mocked(getPollStatistics).mockResolvedValue(numbers);
  });

  it("shows the common numbers, the weeks and the hardest question, but never answers of an open question", async () => {
    renderWithProviders(<PollStatistics />);

    expect(await screen.findByText("75%")).toBeVisible(); // 90 of 120
    const weeks = screen.getByRole("list", { name: "Отговори по седмици" });
    expect(within(weeks).getAllByRole("button")).toHaveLength(3);
    expect(within(weeks).getByRole("button", { name: /Въпрос 2\. 40 отговора, познали 10 \(25%\)/ })).toBeVisible();
    expect(within(weeks).getByRole("button", { name: /Отвореният въпрос\. 12 отговора досега, въпросът още е отворен/ })).toBeVisible();
    expect(screen.getByText("Най-трудният въпрос").closest("section")).toHaveTextContent("25% познали");
    await userEvent.click(screen.getByText("Покажете като таблица"));
    expect(screen.getByRole("table")).toHaveTextContent("още е отворен");
  });

  it("names only people who agreed, and links only to profiles that are open", async () => {
    renderWithProviders(<PollStatistics />);

    const leaders = within((await screen.findByText("Класация")).closest("section")!);
    expect(leaders.getByRole("link", { name: "ani" })).toHaveAttribute("href", "/users/ani");
    expect(leaders.getByText("boris").closest("a")).toBeNull();
    expect(leaders.getByText(/включили „Участвам публично“/)).toBeVisible();
  });

  it("tells a guest to sign in and a pupil where they stand and how to join the ranking", async () => {
    const { unmount } = renderWithProviders(<PollStatistics />);
    expect(await screen.findByRole("link", { name: "Вход" })).toHaveAttribute("href", expect.stringContaining("/login"));
    unmount();

    Object.assign(auth, { isAuthenticated: true, user: { id: 9, username: "maya" } });
    vi.mocked(getPollStatistics).mockResolvedValue({ ...numbers, me: { answers: 5, correct_answers: 4, place: 3, of: 40, streak: 3, in_leaderboard: false } });
    renderWithProviders(<PollStatistics />);
    const mine = within((await screen.findByText("Вашите резултати")).closest("section")!);
    expect(mine.getByText("от 5")).toBeVisible();
    expect(mine.getByText("от 40")).toBeVisible();
    expect(mine.getByText("от вашите отговори са верни")).toBeVisible();
    expect(mine.getByText("3 верни отговора подред. Не спирайте!")).toBeVisible();
    expect(mine.getByRole("link", { name: /Включете „Участвам публично“/ })).toHaveAttribute("href", "/profile?tab=progress");
  });
});
