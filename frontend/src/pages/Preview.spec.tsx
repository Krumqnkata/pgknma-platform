import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Toaster } from "@/components/ui/toaster";
import { approvePreview, getPreview, type Post, type Preview as PreviewData } from "@/lib/api";
import Preview from "@/pages/Preview";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), approvePreview: vi.fn(), getPreview: vi.fn() }));
vi.mock("@/pages/MaintenancePage", () => ({ default: () => null }));
vi.mock("@/pages/Post", () => ({ PostView: ({ post }: { post: Post }) => <h1>{post.title}</h1> }));

const preview = (post: Partial<Post>, more: Partial<PreviewData> = {}): PreviewData => ({
  kind: "post", post: { id: 7, title: "Ново", published: true, allowed: true, published_at: "2026-01-05T10:00:00Z", ...post } as Post,
  sent_by: "Мария", expires_at: "2027-01-02T10:00:00Z", approved: false, can_approve: true, ...more,
});
const show = (data: PreviewData) => {
  vi.mocked(getPreview).mockResolvedValue(data);
  renderWithProviders(<><Routes><Route path="/preview/:key" element={<Preview />} /></Routes><Toaster /></>, { route: "/preview/taina" });
};

describe("a post on its secret address", () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it("says that a change waits, and approves only what was read", async () => {
    vi.mocked(approvePreview).mockResolvedValue(preview({}, { can_approve: false, approved: true }));
    show(preview({}, { change: true, version: "v1" }));
    expect(await screen.findByText(/На сайта още е старата версия/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Вижте я на сайта" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Одобри" }));
    expect(approvePreview).toHaveBeenCalledWith("taina", "v1");
    expect(await screen.findByText("Вече е на сайта.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Вижте я на сайта" })).toHaveAttribute("href", "/post/7");
    expect(screen.queryByRole("button", { name: "Одобри" })).toBeNull();
  });

  it("tells when a change that was read is not the last one", async () => {
    vi.mocked(approvePreview).mockRejectedValue(new Error("Авторът я промени междувременно."));
    show(preview({}, { change: true, version: "v1" }));
    await userEvent.click(await screen.findByRole("button", { name: "Одобри" }));
    expect(await screen.findByText("Авторът я промени междувременно.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Одобри" })).toBeEnabled());
  });

  it("does not say that a post for another day is on the site", async () => {
    show(preview({ published_at: "2099-03-01T10:00:00Z" }, { can_approve: false, approved: true }));
    expect(await screen.findByText(/още не е на сайта/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Вижте я на сайта" })).toBeNull();
  });
});
