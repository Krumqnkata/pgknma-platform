import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import BellSongForm from "@/components/BellSongForm";
import MySongSuggestionsList from "@/components/MySongSuggestionsList";
import { SongVoting } from "@/components/SongVoting";
import { ApiResponseError, deleteMySongSuggestion, getApprovedSongs, getMySongSuggestions, submitBellSongSuggestion, voteForSong, type ApprovedSong } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  deleteMySongSuggestion: vi.fn(), getApprovedSongs: vi.fn(), getMySongSuggestions: vi.fn(), submitBellSongSuggestion: vi.fn(), voteForSong: vi.fn(),
}));
const auth = vi.hoisted(() => ({ isAuthenticated: true, user: { id: 1, username: "ani" } }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
vi.mock("@/hooks/use-settings", () => ({ useSettings: () => ({ settings: {} }) }));
const goToLogin = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/use-go-to-login", () => ({ useGoToLogin: () => goToLogin }));

const song = (id: number, more: Partial<ApprovedSong> = {}): ApprovedSong => ({
  id, title: `Песен ${id}`, link: "https://example.com/x", slot: "morning", note: "", status: "approved", refusal: "", playing_since: null, user_hidden: false, submitted_at: "2026-11-03T09:00:00Z", user_username: "ani", votes: 9, has_voted: false, ...more,
});

describe("songs for the bell", () => {
  beforeEach(() => { vi.clearAllMocks(); auth.isAuthenticated = true; });

  it("say what plays now, and a guest is led to the sign-in instead of a grey button", async () => {
    auth.isAuthenticated = false;
    vi.mocked(getApprovedSongs).mockResolvedValue([song(1), song(2, { playing_since: "2026-12-20", slot: "beforeLunch" })]);
    renderWithProviders(<SongVoting />);
    const now = await screen.findByRole("region", { name: "Сега звучи в училище" });
    expect(within(now).getAllByRole("listitem")).toHaveLength(1);
    expect(now).toHaveTextContent("Преди голямо междучасиеПесен 2Идея на ani. Звучи от 20 декември.");
    await userEvent.click(screen.getByRole("button", { name: "Гласувайте за „Песен 1“" }));
    expect(goToLogin).toHaveBeenCalled();
    expect(voteForSong).not.toHaveBeenCalled();
  });

  it("nothing is said when no song is chosen", async () => {
    vi.mocked(getApprovedSongs).mockResolvedValue([song(1)]);
    renderWithProviders(<SongVoting />);
    await screen.findByRole("button", { name: "Гласувайте за „Песен 1“" });
    expect(screen.queryByText("Сега звучи в училище")).toBeNull();
  });

  it("the same song is refused next to its link", async () => {
    vi.mocked(submitBellSongSuggestion).mockRejectedValue(new ApiResponseError("Линк: Тази песен вече е предложена и чака одобрение.", 400, undefined, ["link"]));
    renderWithProviders(<BellSongForm />);
    const link = screen.getByLabelText(/Линк към песента/);
    await userEvent.type(link, "https://youtu.be/dQw4w9WgXcQ");
    await userEvent.type(screen.getByLabelText("Заглавие на песента"), "Песен");
    await userEvent.click(screen.getByRole("button", { name: /Изпратете/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/^Тази песен вече е предложена и чака одобрение\.$/);
    expect(link).toHaveFocus();
  });

  it("the person reads why a song was refused and deletes any of their own", async () => {
    vi.mocked(getMySongSuggestions).mockResolvedValue([song(1, { status: "rejected", refusal: "Не става за звънец" }), song(2)]);
    vi.mocked(deleteMySongSuggestion).mockResolvedValue();
    renderWithProviders(<MySongSuggestionsList />);
    expect(await screen.findByText(/Не става за звънец/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Изтрийте „Песен 2“" }));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("заедно с гласовете и с точките за одобрението");
    await userEvent.click(within(question).getByRole("button", { name: "Изтрийте" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(deleteMySongSuggestion).toHaveBeenCalledWith(2);
  });
});
