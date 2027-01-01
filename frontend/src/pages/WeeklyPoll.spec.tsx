import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getPastPolls, getPollStatistics, getWeeklyPollStatus, submitWeeklyPollAnswer, type PastPoll, type PollQuestion } from "@/lib/api";
import WeeklyPoll from "@/pages/WeeklyPoll";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(), getPastPolls: vi.fn(), getPollStatistics: vi.fn(), getWeeklyPollStatus: vi.fn(), submitWeeklyPollAnswer: vi.fn(),
}));
const auth = vi.hoisted(() => ({ isAuthenticated: false, isLoading: false, user: null as { id: number; username: string } | null }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
const goToLogin = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/use-go-to-login", () => ({ useGoToLogin: () => goToLogin }));

const question: PollQuestion = {
  id: 7, title: "Коя е столицата?", subtitle: "", task_description: "", image_url: null,
  options: [{ id: 1, key: "a", text: "Пловдив", image_url: null }, { id: 2, key: "b", text: "София", image_url: null }],
};
const past = (id: number, more: Partial<PastPoll> = {}): PastPoll => ({
  ...question, id, title: `Въпрос ${id}`, end_date: "2026-12-13T21:59:00Z", explanation: "От 1879 г.", correct: "b", selected: null, answers: 5, right_answers: 3, ...more,
});

describe("the question of the week", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.clearAllMocks();
    Object.assign(auth, { isAuthenticated: false, user: null });
    vi.mocked(getWeeklyPollStatus).mockResolvedValue({ is_locked: false, unlocks_at: null, question, last_result: null });
    vi.mocked(getPastPolls).mockResolvedValue({ results: [], has_more: false });
    vi.mocked(getPollStatistics).mockResolvedValue({ total_participants: 0, total_answers: 0, correct_answers: 0, leaderboard: [], weeks: [], hardest: null, easiest: null, me: null });
  });

  it("is seen by a guest, whose choice waits until they sign in", async () => {
    const { unmount } = renderWithProviders(<WeeklyPoll />);
    await userEvent.click(await screen.findByRole("radio", { name: /София/ }));
    await userEvent.click(screen.getByRole("button", { name: "Влезте, за да отговорите" }));
    expect(goToLogin).toHaveBeenCalled();
    expect(submitWeeklyPollAnswer).not.toHaveBeenCalled();
    unmount();

    Object.assign(auth, { isAuthenticated: true, user: { id: 1, username: "ani" } });
    vi.mocked(submitWeeklyPollAnswer).mockResolvedValue({ is_locked: true, unlocks_at: null, question, last_result: { questionId: 7, selected: "b", correct: "b", explanation: "От 1879 г." } });
    renderWithProviders(<WeeklyPoll />);
    expect(await screen.findByRole("radio", { name: /София/ })).toBeChecked();
    expect(screen.queryByText("От 1879 г.")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Изпратете" }));
    expect(submitWeeklyPollAnswer).toHaveBeenCalledWith(7, 2);
    expect(await screen.findByText("От 1879 г.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Изпратете" })).toBeNull();
  });

  it("shows the past questions with the right answer, why, and some more on request", async () => {
    vi.mocked(getPastPolls).mockImplementation(async (page) => (page === 1 ? { results: [past(1, { selected: "a" })], has_more: true } : { results: [past(2)], has_more: false }));
    renderWithProviders(<WeeklyPoll />);
    const old = await screen.findByRole("button", { name: /Въпрос 1/ });
    expect(old).toHaveTextContent("познали 3 от 5");
    expect(old).toHaveTextContent("Не познахте");
    await userEvent.click(old);
    const answers = within(screen.getByRole("region", { name: /Въпрос 1/ })).getAllByRole("listitem");
    expect(answers.map((row) => row.textContent)).toEqual(["aПловдивВашият", "bСофияВерен"]);
    expect(screen.getByText("От 1879 г.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Покажете още" }));
    expect(await screen.findByRole("button", { name: /Въпрос 2/ })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Покажете още" })).toBeNull());
  });

  it("keeps the past questions in a week without a question", async () => {
    vi.mocked(getWeeklyPollStatus).mockResolvedValue({ is_locked: false, unlocks_at: null, question: null, last_result: null });
    vi.mocked(getPastPolls).mockResolvedValue({ results: [past(1)], has_more: false });
    renderWithProviders(<WeeklyPoll />);
    expect(await screen.findByText("Няма активна анкета")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Минали въпроси" })).toBeInTheDocument();
  });
});
