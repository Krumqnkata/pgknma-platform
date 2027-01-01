import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Comments from "@/components/Comments";
import { deleteMyComment, editMyComment, getComments, type Comment } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(), getComments: vi.fn(), editMyComment: vi.fn(), deleteMyComment: vi.fn(),
}));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => ({ isAuthenticated: true, user: { id: 1, username: "ani" } }) }));
vi.mock("@/hooks/use-settings", () => ({ useSettings: () => ({ settings: { enable_comments: true } }) }));

const comment = (id: number, username: string | null, content: string, more: Partial<Comment> = {}) => ({
  id, post_id: 5, username, avatar_url: null, site_role: null, equipped_rewards: [], content, created_at: `2026-12-0${id}T09:00:00Z`,
  parent_id: null, parent_username: null, parent_site_role: null, reply_count: 0, ...more,
} as Comment);
const show = (...comments: Comment[]) => {
  vi.mocked(getComments).mockResolvedValue(comments);
  renderWithProviders(<Comments postId="5" />);
};
const place = async (id: number) => (await waitFor(() => {
  const found = document.getElementById(`comment-${id}`);
  if (!found) throw new Error("not yet");
  return found;
}));

describe("comments under a post", () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it("keeps the answers under the place of a deleted comment", async () => {
    show(comment(1, null, "", { is_deleted: true }), comment(2, "boris", "В петък", { parent_id: 1 }));
    const deleted = await place(1);
    expect(deleted).toHaveTextContent("Коментарът е изтрит.");
    expect(within(deleted).queryByRole("button", { name: "Отговор" })).toBeNull();
    await userEvent.click(within(deleted).getByRole("button", { name: /Покажете 1 отговор/ }));
    expect(within(deleted).getByText("В петък")).toBeInTheDocument();
  });

  it("lets people correct only their own comment, in its place", async () => {
    vi.mocked(editMyComment).mockResolvedValue(comment(1, "ani", "Грешка"));
    show(comment(1, "ani", "Гршка"), comment(2, "boris", "Чужд"));
    expect(within(await place(2)).queryByRole("button", { name: "Поправи" })).toBeNull();
    const own = await place(1);
    await userEvent.click(within(own).getByRole("button", { name: "Поправи" }));
    const field = within(own).getByRole("textbox", { name: "Поправи коментара" });
    expect(field).toHaveFocus();
    expect(within(own).getByRole("button", { name: "Запазете" })).toBeDisabled(); // nothing is changed yet
    await userEvent.clear(field);
    await userEvent.type(field, "Грешка ");
    vi.mocked(getComments).mockResolvedValue([comment(1, "ani", "Грешка", { edited_at: "2026-12-05T10:00:00Z" })]);
    await userEvent.click(within(own).getByRole("button", { name: "Запазете" }));
    expect(editMyComment).toHaveBeenCalledWith(1, "Грешка");
    await waitFor(() => expect(own).toHaveTextContent(/поправен/));
    expect(within(own).queryByRole("textbox")).toBeNull();
  });

  it("asks before a deletion and says what stays", async () => {
    vi.mocked(deleteMyComment).mockResolvedValue();
    show(comment(1, "ani", "Кога?"), comment(2, "boris", "Утре", { parent_id: 1 }));
    await userEvent.click(within(await place(1)).getByRole("button", { name: "Изтрийте" }));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("отговорите под него остават");
    expect(deleteMyComment).not.toHaveBeenCalled();
    await userEvent.click(within(question).getByRole("button", { name: "Изтрийте" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(deleteMyComment).toHaveBeenCalledWith(1);
  });
});
