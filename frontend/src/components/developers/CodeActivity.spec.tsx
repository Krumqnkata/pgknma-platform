import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CodeActivity } from "@/components/developers/CodeActivity";
import type { CodeActivity as Activity } from "@/lib/api";
import { siteDateKey } from "@/lib/date-time";
import { DEFAULT_CONTENT } from "@/lib/site-content";
import { renderWithProviders } from "@/test/render";

const getCodeActivity = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), getCodeActivity }));

const DAY = 86_400_000;
const change = (more: Partial<Activity["changes"][number]>) => ({
  number: 7, title: "Добавихме видеа", translated: false, author: "krumqnkata", at: new Date(Date.now() - 3 * DAY).toISOString(), added: 9689, removed: 7, files: 126, ...more,
});
const activity: Activity = {
  repository: "Krumqnkata/pgknma-platform", commits: 619, merged: 20, days_of_work: 102, from: "2025-12-22", days: [2, 0, 1, ...Array<number>(364).fill(0)],
  changes: [change({}), change({ number: 6, title: "Add films", author: "guest", files: 1, removed: 0 })], languages: [{ name: "Python", share: 54.2 }, { name: "CSS", share: 6.7 }],
};

describe("Какво се прави по сайта", () => {
  beforeEach(() => { getCodeActivity.mockReset().mockResolvedValue(activity); });

  it("shows the accepted changes with the name from the team and a link to GitHub", async () => {
    renderWithProviders(<CodeActivity />);
    const link = await screen.findByRole("link", { name: "Добавихме видеа" });
    expect(link).toHaveAttribute("href", "https://github.com/Krumqnkata/pgknma-platform/pull/7");
    expect(link.closest("li")).toHaveTextContent("Крум, преди 3 дни");
    expect(link.closest("li")).toHaveTextContent("+9689 −7 реда в 126 файла");
    const other = screen.getByRole("link", { name: "Add films" });
    expect(other).toHaveAttribute("lang", "en");
    expect(other.closest("li")).toHaveTextContent("guest, преди 3 дни");
    expect(other.closest("li")).toHaveTextContent("в 1 файл");
    expect(screen.getByRole("region", { name: DEFAULT_CONTENT.team.code_title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: DEFAULT_CONTENT.team.code_button })).toHaveAttribute("href", "https://github.com/Krumqnkata/pgknma-platform");
    expect(screen.getByText("619")).toBeInTheDocument();
    expect(screen.getByText("54%")).toBeInTheDocument();
  });

  it("says what is in the touched day", async () => {
    renderWithProviders(<CodeActivity />);
    const days = await screen.findByRole("img", { name: /Най-много промени за ден: 2, на 22 декември/ });
    const touch = (index: number) => fireEvent.pointerDown(days.querySelector(`[data-day="${index}"]`)!);
    touch(2);
    expect(screen.getByText("сряда, 24 декември: 1 промяна")).toBeInTheDocument();
    touch(1);
    expect(screen.getByText("вторник, 23 декември: без промени")).toBeInTheDocument();
    touch(0);
    expect(screen.getByText("понеделник, 22 декември: 2 промени")).toBeInTheDocument();
  });

  it("says that the AI has translated only when it has", async () => {
    renderWithProviders(<CodeActivity />);
    await screen.findByText("Добавихме видеа");
    expect(screen.queryByText(/преведени от ИИ/)).not.toBeInTheDocument();
    getCodeActivity.mockResolvedValue({ ...activity, changes: [change({ translated: true })] });
    renderWithProviders(<CodeActivity />);
    expect(await screen.findByText(/преведени от ИИ/)).toBeInTheDocument();
  });

  it.each([
    ["there is nothing to show yet", "success", () => getCodeActivity.mockResolvedValue(null)],
    ["the server has a problem", "error", () => getCodeActivity.mockRejectedValue(new Error("502"))],
  ])("is not there when %s", async (_, status, answer) => {
    answer();
    const { container, queryClient } = renderWithProviders(<CodeActivity />);
    await waitFor(() => expect(queryClient.getQueryState(["code-activity"])?.status).toBe(status));
    expect(container).toBeEmptyDOMElement();
  });

  it("the squares end with today", () => {
    expect(siteDateKey(Date.parse(activity.from) + (activity.days.length - 1) * DAY)).toBe("2026-12-23");
  });
});
