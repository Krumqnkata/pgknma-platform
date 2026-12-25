import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import TeamBar from "./TeamBar";
import { apiRequest } from "@/lib/api_auth";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api_auth", async (original) => ({ ...await original<object>(), apiRequest: vi.fn() }));

const links = {
  edit: { label: "Редактирай", title: "Редактирай „Новина“", url: "/admin/blog/posts/4/change/" },
  statistics: null,
  new: [{ title: "Публикация", url: "/admin/blog/posts/add/" }],
  admin: "/admin/",
};

describe("TeamBar", () => {
  beforeEach(() => { vi.mocked(apiRequest).mockImplementation(async () => new Response(JSON.stringify(links))); });
  afterEach(() => { localStorage.clear(); vi.mocked(apiRequest).mockReset(); });

  it("shows only what the server allows", async () => {
    renderWithProviders(<TeamBar />);
    expect(await screen.findByRole("link", { name: "Редактирай „Новина“" })).toHaveAttribute("href", "/admin/blog/posts/4/change/");
    expect(screen.queryByText("Анализ")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ново" }));
    expect(await screen.findByRole("menuitem", { name: "Публикация" })).toHaveAttribute("href", "/admin/blog/posts/add/");
  });

  it("stays hidden until it is wanted again", async () => {
    const first = renderWithProviders(<TeamBar />);
    await userEvent.click(await screen.findByRole("button", { name: "Скрий лентата за екипа" }));
    first.unmount();
    vi.mocked(apiRequest).mockClear();
    renderWithProviders(<TeamBar />);
    expect(apiRequest).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Покажи лентата за екипа" }));
    expect(await screen.findByRole("navigation", { name: "Лента за екипа" })).toBeInTheDocument();
  });

  it("says nothing when it cannot be loaded", async () => {
    vi.mocked(apiRequest).mockResolvedValue(new Response("", { status: 403 }));
    const { container } = renderWithProviders(<TeamBar />);
    await vi.waitFor(() => expect(apiRequest).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
