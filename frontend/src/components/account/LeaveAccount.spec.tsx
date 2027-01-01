import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LeaveAccount } from "@/components/account/LeaveAccount";
import { WritingStopped } from "@/components/account/WritingStopped";
import { ReturnAccount } from "@/components/auth/ReturnAccount";
import type { Leaving } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

const api = vi.hoisted(() => ({ deactivateMyAccount: vi.fn(), deleteMyAccount: vi.fn(), downloadMyPersonalData: vi.fn(), getLeaving: vi.fn(), returnMyAccount: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), ...api }));
const auth = vi.hoisted(() => ({ leave: vi.fn(), user: { id: 1, username: "ivan", has_password: true } }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
const router = vi.hoisted(() => ({ hash: "", navigate: vi.fn() }));
vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()), useLocation: () => ({ hash: router.hash, pathname: "/login", search: "" }), useNavigate: () => router.navigate,
}));

const leaving: Leaving = {
  may: true, days: 30, needs_password: true, goes: { points: 240, badges: 1, rewards: 0, conversations: 0 }, stays: { comments: 12, memes: 1, songs: 0, posts: 0 },
};
const open = (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  return within(screen.getByRole("alertdialog"));
};

describe("leaving the account", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.user.has_password = true;
    api.getLeaving.mockResolvedValue(leaving);
    api.deactivateMyAccount.mockResolvedValue({ letter: true });
    api.deleteMyAccount.mockResolvedValue({ delete_on: "2027-01-25", letter: false });
  });

  it("stops the account only with a password", async () => {
    renderWithProviders(<LeaveAccount />);
    const dialog = open("Спрете профила");
    expect(dialog.getByRole("button", { name: "Спрете профила" })).toBeDisabled();
    fireEvent.change(dialog.getByLabelText(/Паролата ви/), { target: { value: "тайна" } });
    fireEvent.click(dialog.getByRole("button", { name: "Спрете профила" }));
    await waitFor(() => expect(api.deactivateMyAccount).toHaveBeenCalledWith("тайна"));
    await waitFor(() => expect(auth.leave).toHaveBeenCalledWith(true), { timeout: 3000 });
  });

  it("says what goes and what stays before deleting", async () => {
    renderWithProviders(<LeaveAccount />);
    expect(api.getLeaving).not.toHaveBeenCalled();
    const dialog = open("Изтрийте профила");
    expect(await dialog.findByText("профилът, снимката и известията, 240 точки и 1 значка")).toBeInTheDocument();
    expect(dialog.getByText("12 коментара и 1 меме")).toBeInTheDocument();
    fireEvent.change(dialog.getByLabelText(/Паролата ви/), { target: { value: "грешна" } });
    api.deleteMyAccount.mockRejectedValueOnce(new Error("Сегашна парола: Грешна парола."));
    fireEvent.click(dialog.getByRole("button", { name: "Изтрийте профила" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("Грешна парола");
    expect(auth.leave).not.toHaveBeenCalled();
  });

  it("asks for a word from those who sign in with Google", async () => {
    auth.user.has_password = false;
    api.getLeaving.mockResolvedValue({ ...leaving, needs_password: false });
    renderWithProviders(<LeaveAccount />);
    const dialog = open("Изтрийте профила");
    const field = await dialog.findByLabelText(/Напишете ИЗТРИЙ/);
    fireEvent.change(field, { target: { value: "да" } });
    expect(dialog.getByRole("button", { name: "Изтрийте профила" })).toBeDisabled();
    fireEvent.change(field, { target: { value: "изтрий" } });
    fireEvent.click(dialog.getByRole("button", { name: "Изтрийте профила" }));
    await waitFor(() => expect(api.deleteMyAccount).toHaveBeenCalledWith({ word: "изтрий" }));
  });

  it("tells the team who may delete them", async () => {
    api.getLeaving.mockResolvedValue({ ...leaving, may: false });
    renderWithProviders(<LeaveAccount />);
    const dialog = open("Изтрийте профила");
    expect(await dialog.findByText(/само друг администратор/)).toBeInTheDocument();
    expect(dialog.queryByRole("button", { name: "Изтрийте профила" })).toBeNull();
  });
});

describe("the link in the letter", () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it("is not there without a token", () => {
    router.hash = "";
    renderWithProviders(<ReturnAccount />);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("brings the account back only after a press and takes the token out of the address", async () => {
    router.hash = "#return=abc:def";
    api.returnMyAccount.mockResolvedValue({ username: "ivan" });
    renderWithProviders(<ReturnAccount />);
    expect(api.returnMyAccount).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Върнете профила ми" }));
    expect(await screen.findByText(/„ivan“ е върнат/)).toBeInTheDocument();
    expect(api.returnMyAccount).toHaveBeenCalledWith("abc:def");
    expect(router.navigate).toHaveBeenCalledWith("/login", { replace: true });
  });

  it("says when the link is not good any more", async () => {
    router.hash = "#return=old";
    api.returnMyAccount.mockRejectedValue(new Error("Връзката вече не важи."));
    renderWithProviders(<ReturnAccount />);
    fireEvent.click(screen.getByRole("button", { name: "Върнете профила ми" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("не важи");
  });
});

it("says until when and why somebody may only read", () => {
  renderWithProviders(<WritingStopped stopped={{ until: "2027-01-02T15:05:00+02:00", reason: "Обиди" }} />);
  expect(screen.getByText(/До 2 януари/)).toHaveTextContent("15:05 ч. можете само да четете");
  expect(screen.getByText("Причина: Обиди")).toBeInTheDocument();
});
