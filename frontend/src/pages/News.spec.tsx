import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getPosts, type PostCard } from "@/lib/api";
import News from "@/pages/News";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getPosts: vi.fn(),
}));

const card = (id: number, title: string, category: string) => ({
  id, title, hook: "Кратко", banner: null, author_username: "ivan", author_site_role: null, gallery: [],
  categories: [{ id, full_name: category, short_name: category }], created_at: "2026-12-01T09:00:00Z",
  published_at: null, published: true, allowed: true, views_this_month: 0, photo_count: 0, read_time: 1,
} as unknown as PostCard);

describe("news page", () => {
  beforeEach(() => {
    vi.mocked(getPosts).mockReset().mockImplementation(async (search = "") => (
      search ? [card(2, "Роботика", "Спорт")] : [card(1, "Концерт", "Култура"), card(2, "Роботика", "Спорт")]
    ));
  });

  it("asks the server when searching, because the list has no article text", async () => {
    const user = userEvent.setup();
    renderWithProviders(<News />);
    expect(await screen.findByRole("link", { name: "Концерт" })).toBeInTheDocument();
    expect(getPosts).toHaveBeenCalledWith();

    await user.type(screen.getByRole("searchbox"), " финал ");
    await vi.waitFor(() => expect(getPosts).toHaveBeenLastCalledWith("финал"));
    await vi.waitFor(() => expect(screen.queryByRole("link", { name: "Концерт" })).not.toBeInTheDocument());
    expect(await screen.findByRole("link", { name: "Роботика" })).toBeInTheDocument();
  });

  it("keeps the search in the address, so that „Назад“ from an article finds it", async () => {
    const user = userEvent.setup();
    const Address = () => <output>{useLocation().search}</output>;
    renderWithProviders(<><News /><Address /></>, { route: "/news?q=роботика" });
    expect(screen.getByRole("searchbox")).toHaveValue("роботика");
    expect(await screen.findByRole("link", { name: "Роботика" })).toBeInTheDocument();
    expect(getPosts).toHaveBeenCalledWith("роботика");

    await user.click(screen.getByRole("button", { name: "Спорт" }));
    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "мач");
    await vi.waitFor(() => expect(Object.fromEntries(new URLSearchParams(screen.getByRole("status").textContent ?? ""))).toEqual({ q: "мач", category: "Спорт" }));
  });

  it("filters by category without asking the server again", async () => {
    const user = userEvent.setup();
    renderWithProviders(<News />);
    await user.click(await screen.findByRole("button", { name: "Култура" }));
    expect(screen.queryByRole("link", { name: "Роботика" })).not.toBeInTheDocument();
    expect(getPosts).toHaveBeenCalledTimes(1);
  });
});
